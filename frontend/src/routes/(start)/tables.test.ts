import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BARE_TABLE_FIELDS, TABLE_ID } from "#lib/table.fixtures.ts";
import { seriesAt } from "#lib/series.fixtures.ts";
import { table as tableWithResult } from "#lib/result.fixtures.ts";
import {
    AUTH_START_PATH,
    LOGIN_PATH,
    CALL_MODE,
    MODE_QUERY_NAME,
    SIGNED_IN_AGAIN_QUERY_NAME,
    TABLE_ABORT_AGREE_SUFFIX,
    TABLE_ABORT_REFUSE_SUFFIX,
    TABLE_CARD_SUFFIX,
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
    TABLE_LIST_SUFFIX,
    TABLE_NEW_SERIES_SUFFIX,
    TABLE_NEXT_SETTINGS_SUFFIX,
    TABLE_PUSHING_GRAND_HAND_SUFFIX,
    TABLE_PUSHING_PUSH_SUFFIX,
    TABLE_PUSHING_PUT_BACK_SUFFIX,
    TABLE_PUSHING_TAKE_SUFFIX,
    TABLE_READY_SUFFIX,
    TABLE_SERIES_END_AGREE_SUFFIX,
    TABLE_SERIES_END_REFUSE_SUFFIX,
    TABLE_STYLE_SUFFIX,
    TABLE_AUCTION_BID_SUFFIX,
    TABLE_AUCTION_HOLD_SUFFIX,
    TABLE_AUCTION_PASS_SUFFIX,
    TABLE_AUCTION_PLAN_SUFFIX,
    TABLE_AUCTION_PLAY_SUFFIX,
    TABLE_SIT_SUFFIX,
    TABLE_STAND_SUFFIX,
    TABLE_STOP_PLAYING_SUFFIX,
    TABLES_PATH,
} from "#lib/wire.ts";
import {
    answerAbort,
    answerSeriesEnd,
    playCard,
    readGameSheet,
    readTable,
    chooseStyle,
    setAuctionPlan,
    sitDown,
    standUp,
    stopPlaying,
    takeDeclaringStep,
    takePushingStep,
    takeAuctionStep,
    seatedAgentsKey,
    streamedAgentFactsAfter,
    type Chair,
    type Options,
    type Table,
} from "./tables.ts";
import { changeNextSettings, markReady, seriesNumberOf, startNewSeries, weiter } from "./seriesCommands.ts";
import { readSeriesList } from "./seriesList.ts";

class FakeEventSource {
    static last: FakeEventSource;
    onerror: (() => void) | null = null;
    private readonly listeners = new Map<string, (event: MessageEvent<string>) => void>();
    close = vi.fn();
    constructor(readonly url: string) {
        FakeEventSource.last = this;
    }
    addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
        this.listeners.set(type, listener);
    }
    // A message as the browser hands it to the stream's unnamed listener.
    message(data: string) {
        this.listeners.get("message")?.({ data } as MessageEvent<string>);
    }
}

describe("watchTable after a stream error", () => {
    // The marker is taken once per document, so each test loads the module afresh.
    let watchTable: typeof import("./tables.ts").watchTable;
    let readTableAfresh: typeof import("./tables.ts").readTable;
    const assign = vi.fn();
    const reload = vi.fn();
    let answers: ((status: number) => void)[];

    const replaceState = vi.fn();

    function location(search: string) {
        vi.stubGlobal("location", { assign, reload, href: `https://skat.test/t/${TABLE_ID}${search}` });
    }

    beforeEach(async () => {
        vi.resetModules();
        ({ watchTable, readTable: readTableAfresh } = await import("./tables.ts"));
        assign.mockClear();
        reload.mockClear();
        replaceState.mockClear();
        vi.stubGlobal("history", { state: null, replaceState });
        answers = [];
        vi.stubGlobal("EventSource", FakeEventSource);
        // The stream reader listens for the tab's visibility; these tests never change it.
        vi.stubGlobal("document", { addEventListener: vi.fn(), removeEventListener: vi.fn() });
        vi.stubGlobal(
            "fetch",
            vi.fn(
                () =>
                    new Promise<Response>((resolve) =>
                        answers.push((status) => {
                            resolve(new Response(null, { status }));
                        }),
                    ),
            ),
        );
        vi.stubGlobal("performance", { now: () => 1_000 });
        location("");
    });

    afterEach(() => {
        vi.unstubAllGlobals();
    });

    function answer(index: number, status: number) {
        const respond = answers[index];
        if (respond === undefined) throw new Error(`no check ${String(index)} was asked`);
        respond(status);
    }

    function fail() {
        FakeEventSource.last.onerror?.();
    }

    async function settle() {
        await new Promise((resolve) => setTimeout(resolve, 0));
    }

    async function refuseAfterTheFirstRead() {
        const reading = readTableAfresh(TABLE_ID);
        answer(0, 200);
        await reading;
        watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
        fail();
        answer(1, 401);
        await settle();
    }

    it("signs in once when two errors overlap and both checks answer 401", async () => {
        watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
        fail();
        fail();
        expect(answers).toHaveLength(1);

        answer(0, 401);
        await settle();

        expect(assign).toHaveBeenCalledTimes(1);
        expect(String(assign.mock.calls[0]?.[0])).toContain(AUTH_START_PATH);
        expect(reload).not.toHaveBeenCalled();
    });

    it.each([
        [404, "notFound"],
        [429, "tooMany"],
    ])("hands a %i refusal to the page as %s and signs nobody in", async (status, refusal) => {
        const onRefusal = vi.fn();
        watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), onRefusal);
        fail();
        answer(0, status);
        await settle();

        expect(onRefusal.mock.calls).toEqual([[refusal]]);
        expect(assign).not.toHaveBeenCalled();
        expect(reload).not.toHaveBeenCalled();
    });

    it("checks again after a check that found only a lost connection", async () => {
        watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
        fail();
        answer(0, 500);
        await settle();
        fail();
        answer(1, 401);
        await settle();

        expect(assign).toHaveBeenCalledTimes(1);
    });

    it("treats a failed check as a lost connection", async () => {
        vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
        const stop = watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
        fail();
        await settle();

        expect(assign).not.toHaveBeenCalled();
        expect(reload).not.toHaveBeenCalled();
        stop();
    });

    it("closes the stream on an ended view, hands it on once and ignores a later error", async () => {
        const onTable = vi.fn();
        const onConnection = vi.fn();
        watchTable(TABLE_ID, onTable, vi.fn(), onConnection, vi.fn());
        const ended = {
            id: TABLE_ID,
            hand: null,
            series: null,
            ended: {
                reason: "empty",
                empty_seconds: 1800,
                unplayed_days: null,
                closed_by_name: null,
                standings: null,
                game_count: null,
            },
        };

        FakeEventSource.last.message(JSON.stringify(ended));
        fail();
        await settle();

        expect(FakeEventSource.last.close).toHaveBeenCalledOnce();
        expect(onTable).toHaveBeenCalledExactlyOnceWith(ended);
        expect(onConnection).not.toHaveBeenCalledWith(false);
        expect(answers).toHaveLength(0);
    });

    it("ignores a check that answers after the page stopped watching", async () => {
        const stop = watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
        fail();
        stop();
        answer(0, 401);
        await settle();

        expect(assign).not.toHaveBeenCalled();
        expect(FakeEventSource.last.close).toHaveBeenCalled();
    });

    it("ignores errors that come after the sign-in navigation started", async () => {
        watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
        fail();
        answer(0, 401);
        await settle();
        fail();

        expect(answers).toHaveLength(1);
    });

    it("shows the signed-out page instead of going to the issuer again when the page was reached by signing in a moment ago", async () => {
        location(`?${SIGNED_IN_AGAIN_QUERY_NAME}=1`);
        await refuseAfterTheFirstRead();

        expect(assign).toHaveBeenCalledExactlyOnceWith(LOGIN_PATH);
        expect(reload).not.toHaveBeenCalled();
    });

    it.each([
        ["a server error", 500],
        ["an ended session", 401],
        ["a table that does not exist", 404],
    ])("removes the marker from the address bar when the first read meets %s", async (_name, status) => {
        location(`?${SIGNED_IN_AGAIN_QUERY_NAME}=1&other=2`);
        const reading = readTableAfresh(TABLE_ID);
        answer(0, status);
        await reading;

        expect(replaceState).toHaveBeenCalledTimes(1);
        expect(String(replaceState.mock.calls[0]?.[2])).toBe(`https://skat.test/t/${TABLE_ID}?other=2`);
    });

    it("leaves the address alone when it carries no marker", () => {
        void readTableAfresh(TABLE_ID);

        expect(replaceState).not.toHaveBeenCalled();
    });

    it("signs in again when the page reached by signing in has been open past the window", async () => {
        location(`?${SIGNED_IN_AGAIN_QUERY_NAME}=1`);
        vi.stubGlobal("performance", { now: () => 3_600_000 });
        await refuseAfterTheFirstRead();

        expect(assign).toHaveBeenCalledTimes(1);
    });

    describe("in a frame", () => {
        const CALL_SEARCH = `?${MODE_QUERY_NAME}=${CALL_MODE}`;

        function frame(framed: boolean) {
            const top = {};
            vi.stubGlobal("window", { self: framed ? {} : top, top });
        }

        async function refuse() {
            watchTable(TABLE_ID, vi.fn(), vi.fn(), vi.fn(), vi.fn());
            fail();
            answer(0, 401);
            await settle();
        }

        it("reloads and never navigates when a framed call-mode page is refused", async () => {
            frame(true);
            location(`${CALL_SEARCH}&${SIGNED_IN_AGAIN_QUERY_NAME}=1`);
            vi.stubGlobal("performance", { now: () => 3_600_000 });
            await refuseAfterTheFirstRead();

            expect(reload).toHaveBeenCalledTimes(1);
            expect(assign).not.toHaveBeenCalled();
        });

        it.each([
            ["a framed page without the call mode", true, ""],
            ["a top-level call-mode page", false, CALL_SEARCH],
        ])("signs in through the issuer for %s", async (_name, framed, search) => {
            frame(framed);
            location(search);
            await refuse();

            expect(assign).toHaveBeenCalledTimes(1);
            expect(reload).not.toHaveBeenCalled();
        });
    });

    it("hands messages to the page and marks the connection", () => {
        const onTable = vi.fn();
        const onConnection = vi.fn();
        watchTable(TABLE_ID, onTable, vi.fn(), onConnection, vi.fn());
        const shown = { id: TABLE_ID, hand: null, series: null, ended: null };
        FakeEventSource.last.message(JSON.stringify(shown));

        expect(FakeEventSource.last.url).toContain(TABLES_PATH);
        expect(onTable).toHaveBeenCalledWith(shown);
        expect(FakeEventSource.last.close).not.toHaveBeenCalled();
        expect(onConnection).toHaveBeenCalledWith(true);
    });
});

describe("asking for a table", () => {
    const reload = vi.fn();
    const NO_RULES: Options = {
        show_running_points: false,
        kontra: null,
        bock: null,
        ramsch: null,
        give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
    };
    const table = {
        id: TABLE_ID,
        version: 1,
        chairs: [],
        watchers: 0,
        hand: null,
        passed_in: null,
        series: null,
        aborted: null,
        options: null,
        ended: null,
    };

    beforeEach(() => {
        reload.mockClear();
        vi.stubGlobal("location", { reload, href: `https://skat.test/t/${TABLE_ID}` });
    });

    afterEach(() => {
        vi.unstubAllGlobals();
    });

    function answerWith(response: Response | Error) {
        vi.stubGlobal(
            "fetch",
            response instanceof Error ? vi.fn().mockRejectedValue(response) : vi.fn().mockResolvedValue(response),
        );
    }

    it("returns the table that was answered", async () => {
        answerWith(Response.json(table));

        expect(await readTable(TABLE_ID)).toEqual({ kind: "table", table });
    });

    it("sends the command id and the chair when sitting down", async () => {
        answerWith(Response.json(table));

        expect(await sitDown(TABLE_ID, 2, "command-1")).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_SIT_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-1", seat: 2 });
    });

    it("sends only the command id when stopping play at the series' end", async () => {
        answerWith(Response.json(table));

        expect(await stopPlaying(TABLE_ID, "command-3")).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_STOP_PLAYING_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-3" });
    });

    it("sends only the command id when standing up", async () => {
        answerWith(Response.json(table));

        expect(await standUp(TABLE_ID, "command-2")).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_STAND_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-2" });
    });

    it.each([
        { series: seriesAt({ number: 3 }), expected: 3 },
        { series: null, expected: 1 },
    ])("names series $expected for a table whose series is $series", ({ series, expected }) => {
        expect(seriesNumberOf({ series })).toBe(expected);
    });

    it("sends the command id, the result's ordinal and the series' number when ready", async () => {
        answerWith(Response.json(table));

        expect(await markReady(TABLE_ID, "command-3", 4, 2)).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_READY_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-3", ordinal: 4, series: 2 });
    });

    it.each([
        { step: { action: "take" } as const, suffix: TABLE_DECLARING_TAKE_SUFFIX, body: {} },
        {
            step: {
                action: "put_back",
                cards: [
                    { suit: "karo", rank: "seven" },
                    { suit: "herz", rank: "ace" },
                ],
            } as const,
            suffix: TABLE_DECLARING_PUT_BACK_SUFFIX,
            body: {
                cards: [
                    { suit: "karo", rank: "seven" },
                    { suit: "herz", rank: "ace" },
                ],
            },
        },
        {
            step: { action: "declare", game: "null", hand: false, ouvert: false, announcement: "none" } as const,
            suffix: TABLE_DECLARING_DECLARE_SUFFIX,
            body: { game: "null", hand: false, ouvert: false, announcement: "none" },
        },
        {
            step: { action: "declare", game: "herz", hand: true, ouvert: false, announcement: "schneider" } as const,
            suffix: TABLE_DECLARING_DECLARE_SUFFIX,
            body: { game: "herz", hand: true, ouvert: false, announcement: "schneider" },
        },
        {
            step: { action: "declare", game: "null", hand: false, ouvert: true, announcement: "none" } as const,
            suffix: TABLE_DECLARING_DECLARE_SUFFIX,
            body: { game: "null", hand: false, ouvert: true, announcement: "none" },
        },
    ])(
        "sends the shown version and a command id with the step $step.action to its own path",
        async ({ step, suffix, body }) => {
            answerWith(Response.json(table));

            expect(await takeDeclaringStep(TABLE_ID, 7, "command-3", step)).toEqual({ kind: "table", table });

            const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
            expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${suffix}`);
            expect(JSON.parse((init as { body: string }).body)).toEqual({
                command_id: "command-3",
                version: 7,
                ...body,
            });
        },
    );

    it.each([
        { step: { action: "take" } as const, suffix: TABLE_PUSHING_TAKE_SUFFIX, body: {} },
        {
            step: {
                action: "put_back",
                cards: [
                    { suit: "karo", rank: "seven" },
                    { suit: "herz", rank: "ace" },
                ],
            } as const,
            suffix: TABLE_PUSHING_PUT_BACK_SUFFIX,
            body: {
                cards: [
                    { suit: "karo", rank: "seven" },
                    { suit: "herz", rank: "ace" },
                ],
            },
        },
        { step: { action: "push" } as const, suffix: TABLE_PUSHING_PUSH_SUFFIX, body: {} },
        { step: { action: "grand_hand" } as const, suffix: TABLE_PUSHING_GRAND_HAND_SUFFIX, body: {} },
    ])(
        "sends the shown version and a command id with the pushing step $step.action to its own path",
        async ({ step, suffix, body }) => {
            answerWith(Response.json(table));

            expect(await takePushingStep(TABLE_ID, 7, "command-3", step)).toEqual({ kind: "table", table });

            const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
            expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${suffix}`);
            expect(JSON.parse((init as { body: string }).body)).toEqual({
                command_id: "command-3",
                version: 7,
                ...body,
            });
        },
    );

    it.each([
        { action: "bid", value: 20, suffix: TABLE_AUCTION_BID_SUFFIX, body: { value: 20 } },
        { action: "hold", value: undefined, suffix: TABLE_AUCTION_HOLD_SUFFIX, body: {} },
        { action: "pass", value: undefined, suffix: TABLE_AUCTION_PASS_SUFFIX, body: {} },
        { action: "play", value: undefined, suffix: TABLE_AUCTION_PLAY_SUFFIX, body: {} },
    ] as const)(
        "sends the version shown with a $action step to its own path",
        async ({ action, value, suffix, body }) => {
            answerWith(Response.json(table));

            expect(await takeAuctionStep(TABLE_ID, "command-3", 7, action, value)).toEqual({ kind: "table", table });

            const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
            expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${suffix}`);
            expect(JSON.parse((init as { body: string }).body)).toEqual({
                command_id: "command-3",
                version: 7,
                ...body,
            });
        },
    );

    it.each([
        { name: "a limit", plan: { kind: "limit", value: 36, mode: "fixed" } },
        { name: "a pass said ahead", plan: { kind: "pass" } },
        { name: "a jump said ahead", plan: { kind: "jump", value: 36 } },
        { name: "no plan, which takes it back", plan: null },
    ] as const)("sends $name as the auction plan, without a version", async ({ plan }) => {
        answerWith(Response.json(table));

        expect(await setAuctionPlan(TABLE_ID, "command-3", plan)).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_AUCTION_PLAN_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-3", plan });
    });

    it("sends the version shown, a command id and only the card when playing a card", async () => {
        answerWith(Response.json(table));

        expect(await playCard(TABLE_ID, 7, "command-4", { suit: "pik", rank: "queen" })).toEqual({
            kind: "table",
            table,
        });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_CARD_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({
            command_id: "command-4",
            version: 7,
            suit: "pik",
            rank: "queen",
        });
    });

    it.each([
        { answer: "agree" as const, suffix: TABLE_ABORT_AGREE_SUFFIX },
        { answer: "refuse" as const, suffix: TABLE_ABORT_REFUSE_SUFFIX },
    ])("sends a command id and no version to $answer aborting the hand", async ({ answer, suffix }) => {
        answerWith(Response.json(table));

        expect(await answerAbort(TABLE_ID, "command-6", answer)).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${suffix}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-6" });
    });

    it.each([
        {
            name: "starts the next series once the series is over",
            series: seriesAt({
                number: 2,
                over: true,
                next_settings: { game_count: 12, options: NO_RULES, revision: 3 },
            }),
            suffix: TABLE_NEW_SERIES_SUFFIX,
            body: { series: 2, settings: 3 },
        },
        {
            name: "marks the result seen while the series runs",
            series: seriesAt({ number: 2 }),
            suffix: TABLE_READY_SUFFIX,
            body: { ordinal: 4, series: 2 },
        },
    ])("sends Weiter as a command that $name", async ({ series, suffix, body }) => {
        answerWith(Response.json(table));

        expect(await weiter(TABLE_ID, { ...tableWithResult(1, { ordinal: 4 }), options: NO_RULES, series })).toEqual({
            kind: "table",
            table,
        });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${suffix}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({
            command_id: expect.any(String) as string,
            ...body,
        });
    });

    it("sends the command id, the series' number and the settings' revision when starting the next series", async () => {
        answerWith(Response.json(table));

        expect(await startNewSeries(TABLE_ID, "command-7", 2, 3)).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_NEW_SERIES_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({
            command_id: "command-7",
            series: 2,
            settings: 3,
        });
    });

    it("sends the series' number, the settings revision, the length and the rules when saving the next series' settings", async () => {
        answerWith(Response.json(table));

        expect(await changeNextSettings(TABLE_ID, "command-8", 2, 1, 12, { show_running_points: true })).toEqual({
            kind: "table",
            table,
        });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_NEXT_SETTINGS_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({
            command_id: "command-8",
            series: 2,
            settings: 1,
            series_length: 12,
            options: { show_running_points: true },
        });
    });

    it("sends the command id and the style id the person chose", async () => {
        const style = "a-style-no-source-names";
        answerWith(Response.json(table));

        expect(await chooseStyle(TABLE_ID, "command-9", style)).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_STYLE_SUFFIX}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-9", style });
    });

    it.each([
        { answer: "agree", suffix: TABLE_SERIES_END_AGREE_SUFFIX },
        { answer: "refuse", suffix: TABLE_SERIES_END_REFUSE_SUFFIX },
    ] as const)("sends the command id alone to $suffix", async ({ answer, suffix }) => {
        answerWith(Response.json(table));

        expect(await answerSeriesEnd(TABLE_ID, "command-8", answer)).toEqual({ kind: "table", table });

        const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
        expect(path).toBe(`${TABLES_PATH}/${TABLE_ID}${suffix}`);
        expect(JSON.parse((init as { body: string }).body)).toEqual({ command_id: "command-8" });
    });

    it("reads the series' list in the order played", async () => {
        answerWith(Response.json({ entries: [{ kind: "ramsch", number: 1 }] }));

        expect(await readSeriesList(TABLE_ID)).toEqual([{ kind: "ramsch", number: 1 }]);
        expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_LIST_SUFFIX}`);
    });

    it.each([
        ["a refusal", new Response(null, { status: 404 })],
        ["an answer that is no list", new Response("<html>", { status: 200 })],
        ["no answer", new Error("offline")],
    ])("reads no list from %s", async (_name, response) => {
        answerWith(response);

        expect(await readSeriesList(TABLE_ID)).toBeNull();
    });

    it("reads the sheet of the numbered game of the series", async () => {
        answerWith(Response.json({ number: 3, cards: null }));

        expect(await readGameSheet(TABLE_ID, 3)).toEqual({ number: 3, cards: null });
        expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe(`${TABLES_PATH}/${TABLE_ID}${TABLE_LIST_SUFFIX}/3`);
    });

    it.each([
        ["a refusal", Response.json({ reason: "no-such-game" }, { status: 404 })],
        ["an answer that is no sheet", new Response("<html>", { status: 200 })],
        ["no answer", new Error("offline")],
    ])("reads no sheet from %s", async (_name, response) => {
        answerWith(response);

        expect(await readGameSheet(TABLE_ID, 3)).toBeNull();
    });

    it("reports a taken chair with who holds it", async () => {
        answerWith(Response.json({ reason: "seat-taken", holder_name: "Anna" }, { status: 409 }));

        expect(await sitDown(TABLE_ID, 1, "command-1")).toEqual({
            kind: "taken",
            holder: "Anna",
        });
    });

    it.each([
        ["a command id that came back with another request", Response.json({ detail: "reused" }, { status: 409 })],
        ["a conflict without a body", new Response(null, { status: 409 })],
        ["a conflict with a null body", Response.json(null, { status: 409 })],
        ["a conflict with a bare text", Response.json("conflict", { status: 409 })],
        ["a stand-up refused because nobody sat", Response.json({ reason: "not-seated" }, { status: 409 })],
    ])("reports %s as failed", async (_name, response) => {
        answerWith(response);

        expect(await standUp(TABLE_ID, "command-1")).toEqual({ kind: "failed" });
    });

    it("reloads to sign in again when the session ended", async () => {
        answerWith(new Response(null, { status: 401 }));

        expect(await readTable(TABLE_ID)).toEqual({ kind: "failed" });
        expect(reload).toHaveBeenCalledTimes(1);
    });

    it("reports a table that does not exist as missing", async () => {
        answerWith(new Response(null, { status: 404 }));

        expect(await readTable(TABLE_ID)).toEqual({ kind: "missing" });
    });

    it.each([
        ["a server error", new Response(null, { status: 500 })],
        ["a body that is not a table", new Response("not json")],
        ["a lost connection", new TypeError("offline")],
    ])("reports %s as failed", async (_name, response) => {
        answerWith(response);

        expect(await readTable(TABLE_ID)).toEqual({ kind: "failed" });
    });
});

describe("the key of the agents that sit", () => {
    const chairOf = (seat: number, occupant_name: string | null, occupant_kind: Chair["occupant_kind"]): Chair => ({
        seat,
        occupant_name,
        occupant_kind,
        is_mine: false,
        is_away: false,
        ready: false,
        total: null,
        hand: null,
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
    });
    const tableOf = (...chairs: Chair[]): Table => ({
        id: TABLE_ID,
        version: 1,
        chairs,
        watchers: 0,
        reactions: [],
        hand: null,
        ...BARE_TABLE_FIELDS,
    });

    it("differs when two agents of one name swap one chair in a wake that skipped versions", () => {
        const before = { ...tableOf(chairOf(1, "Felix", "person"), chairOf(2, "Nova", "agent")), version: 4 };
        const after = { ...before, version: 6 };

        expect(seatedAgentsKey(before, after)).not.toBe(seatedAgentsKey(undefined, before));
    });

    it("differs when a plain-named agent replaces an agent whose name ends in the skipped version", () => {
        const before = { ...tableOf(chairOf(2, "Nova@6", "agent")), version: 4 };
        const after = { ...tableOf(chairOf(2, "Nova", "agent")), version: 6 };

        expect(seatedAgentsKey(before, after)).not.toBe(seatedAgentsKey(undefined, before));
    });

    it("stays the same for the next version while the same agents sit", () => {
        const before = { ...tableOf(chairOf(2, "Nova", "agent")), version: 4 };

        expect(seatedAgentsKey(before, { ...before, version: 5 })).toBe(seatedAgentsKey(undefined, before));
    });
});

describe("streamedAgentFactsAfter", () => {
    const live = { ...BARE_TABLE_FIELDS, id: TABLE_ID, version: 7, chairs: [], watchers: 2, reactions: [], hand: null };
    const ended = {
        ...live,
        version: 8,
        watchers: 0,
        ended: {
            reason: "closed",
            empty_seconds: null,
            unplayed_days: null,
            closed_by_name: null,
            standings: null,
            game_count: null,
        },
    } satisfies Table;
    const none = { version: null, watchers: 0, seated: "" };

    it("follows the version and the watchers of a live table", () => {
        expect(streamedAgentFactsAfter(none, undefined, live)).toMatchObject({ version: 7, watchers: 2 });
    });

    it("keeps the facts before an ended table, which has no agents to read", () => {
        const facts = streamedAgentFactsAfter(none, undefined, live);

        expect(streamedAgentFactsAfter(facts, live, ended)).toBe(facts);
    });
});
