import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { table } from "#lib/cues.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Hand, Table } from "../../routes/(start)/tables.ts";
import { TABLE_SIT_SUFFIX, TABLE_STAND_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import {
    chairTalk,
    resetChairTalk,
    sendSeatCommand,
    settleQuestion,
    TAKEN_NOTICE_MILLISECONDS,
} from "./chairTalk.svelte.ts";
import { sitDown } from "../../routes/(start)/tables.ts";
import { surfaceIntents } from "./intents.ts";

const OPEN = 2;

function answerWith(response: Response): void {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
}

// The path and the chair of each request the page sent.
function requests(): { path: string; seat: number | undefined }[] {
    return vi.mocked(fetch).mock.calls.map(([path, init]) => ({
        path: path as string,
        seat: (JSON.parse((init as { body: string }).body) as { seat?: number }).seat,
    }));
}

const sitPath = (table: Table): string => `${TABLES_PATH}/${table.id}${TABLE_SIT_SUFFIX}`;

// A table whose seat 2 is free, with a hand that waits for a sitter or none.
function openChairTable(handWaits: boolean): Table {
    const dealt = table(1, [10, 10, 10]);
    const chairs = dealt.chairs.map((chair) =>
        chair.seat === OPEN ? { ...chair, occupant_name: null } : { ...chair, is_mine: false },
    );
    return { ...dealt, chairs, hand: { ...(dealt.hand as Hand), waiting_seat: handWaits ? OPEN : null } };
}

describe("sitting and standing through the intents", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        answerWith(Response.json(table(1, [10, 10, 10])));
    });

    afterEach(() => {
        resetChairTalk();
        vi.useRealTimers();
        vi.unstubAllGlobals();
    });

    it("sits at once on a tap when no hand waits for a sitter", () => {
        const table = openChairTable(false);

        surfaceIntents(table).sit(OPEN);

        expect(requests()).toEqual([{ path: sitPath(table), seat: OPEN }]);
        expect(chairTalk.asking).toBeNull();
    });

    it("asks first on a tap while a hand waits, and the yes sits and closes the question", () => {
        const table = openChairTable(true);
        const intents = surfaceIntents(table);

        intents.sit(OPEN);
        expect(chairTalk.asking).toBe(OPEN);
        expect(requests()).toEqual([]);

        intents.answer(OPEN);
        expect(requests()).toEqual([{ path: sitPath(table), seat: OPEN }]);
        expect(chairTalk.asking).toBeNull();
    });

    it("leaves the chair free on the no", () => {
        const intents = surfaceIntents(openChairTable(true));
        intents.sit(OPEN);

        intents.decline();

        expect(chairTalk.asking).toBeNull();
        expect(requests()).toEqual([]);
    });

    it("drops the question once the hand has no open chair", () => {
        surfaceIntents(openChairTable(true)).sit(OPEN);

        settleQuestion(openChairTable(true));
        expect(chairTalk.asking).toBe(OPEN);

        settleQuestion(openChairTable(false));
        expect(chairTalk.asking).toBeNull();
    });

    it("stands through the stand command", () => {
        const table = openChairTable(false);

        surfaceIntents(table).stand();

        expect(requests().map((request) => request.path)).toEqual([`${TABLES_PATH}/${table.id}${TABLE_STAND_SUFFIX}`]);
    });

    it("keeps what a refused chair says until the next seat command", async () => {
        answerWith(
            Response.json({ reason: "not-everyone-agreed", holder_name: null, choice_url: "/choice" }, { status: 409 }),
        );

        await sendSeatCommand(sitDown("t", 1, "command-1"));
        expect(chairTalk.refusal).toEqual({ kind: "not-known-yes", choiceUrl: "/choice" });
        expect(chairTalk.note).toBe("");

        answerWith(Response.json(table(1, [10, 10, 10])));
        await sendSeatCommand(sitDown("t", 1, "command-2"));
        expect(chairTalk.refusal).toBeNull();
    });

    it("tells who got a taken chair for a moment", async () => {
        answerWith(Response.json({ reason: "seat-taken", holder_name: "Cleo" }, { status: 409 }));

        surfaceIntents(openChairTable(false)).sit(OPEN);
        await vi.advanceTimersByTimeAsync(0);
        expect(chairTalk.taken).toBe("Cleo");
        expect(chairTalk.note).toBe("");

        await vi.advanceTimersByTimeAsync(TAKEN_NOTICE_MILLISECONDS);
        expect(chairTalk.taken).toBeNull();
    });

    it("says a command that could not be sent, and a next command clears the word", async () => {
        answerWith(new Response(null, { status: 500 }));
        const intents = surfaceIntents(openChairTable(false));

        intents.stand();
        await vi.advanceTimersByTimeAsync(0);
        expect(chairTalk.note).toBe(words["table.commandFailed"]);

        intents.stand();
        expect(chairTalk.note).toBe("");
    });

    it.each([
        {
            case: "says a copied link",
            writeText: vi.fn().mockResolvedValue(undefined),
            note: words["table.linkCopied"],
        },
        {
            case: "says a link the clipboard refused",
            writeText: vi.fn().mockRejectedValue(new Error("denied")),
            note: words["table.linkCopyFailed"],
        },
    ])("$case", async ({ writeText, note }) => {
        vi.stubGlobal("navigator", { clipboard: { writeText } });
        vi.stubGlobal("location", { origin: "https://skat.test" });

        surfaceIntents(openChairTable(false)).copyLink();
        await vi.advanceTimersByTimeAsync(0);

        expect(chairTalk.note).toBe(note);
    });

    it.each([
        {
            case: "shares the link where the browser offers a share sheet",
            share: vi.fn().mockResolvedValue(undefined),
            copied: 0,
            note: "",
        },
        {
            case: "copies the link and says so in a browser without a share sheet",
            share: undefined,
            copied: 1,
            note: words["table.linkCopied"],
        },
        {
            case: "copies the link when the share sheet refuses it",
            share: vi.fn().mockRejectedValue(new DOMException("refused", "NotAllowedError")),
            copied: 1,
            note: words["table.linkCopied"],
        },
        {
            case: "says nothing after a share the person cancels",
            share: vi.fn().mockRejectedValue(new DOMException("cancelled", "AbortError")),
            copied: 0,
            note: "",
        },
    ])("invites by link and $case", async ({ share, copied, note }) => {
        const writeText = vi.fn().mockResolvedValue(undefined);
        vi.stubGlobal("navigator", { clipboard: { writeText }, ...(share === undefined ? {} : { share }) });
        vi.stubGlobal("location", { origin: "https://skat.test" });
        chairTalk.note = "an earlier note";
        const table = openChairTable(false);

        surfaceIntents(table).invite();
        await vi.advanceTimersByTimeAsync(0);

        expect([writeText.mock.calls.length, chairTalk.note]).toEqual([copied, note]);
        if (share !== undefined)
            expect(share).toHaveBeenCalledWith({ url: expect.stringContaining(table.id) as string });
    });
});
