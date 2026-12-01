import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EVERY_HAND_DEALT, table as dealtTable } from "#lib/cues.fixtures.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { TABLE_AUCTION_HOLD_SUFFIX, TABLE_AUCTION_PLAN_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import { words } from "#lib/words.ts";
import type { Hand, Table } from "../../routes/(start)/tables.ts";
import { chairTalk, resetChairTalk } from "./chairTalk.svelte.ts";
import { auctionIntents } from "./intents.ts";

const ANSWERED_VERSION = 9;

// A table whose auction holds a limit the viewer set.
function tableWithLimit(): Table {
    const dealt = dealtTable(1, EVERY_HAND_DEALT, { declaring: null });
    const plan = { kind: "limit", value: 36, mode: "fixed" } as const;
    return { ...dealt, hand: { ...(dealt.hand as Hand), auction: auctionWith({ plan }) } };
}

function answerWith(response: Response): void {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
}

// The path and the body of the one request the page sent.
function sent(): { path: string; body: unknown } {
    const [path, init] = vi.mocked(fetch).mock.calls[0] ?? [];
    return { path: path as string, body: JSON.parse((init as { body: string }).body) };
}

describe("the auction commands through the intents", () => {
    const table = tableWithLimit();
    const refusal = (): Response => new Response(null, { status: 409 });

    beforeEach(() => {
        chairTalk.note = "an old note";
    });

    afterEach(() => {
        resetChairTalk();
        vi.unstubAllGlobals();
    });

    it("sends a step at the version shown and clears the note the table last wrote", async () => {
        answerWith(Response.json(table));

        const taken = await auctionIntents(table).step("hold");

        expect(taken).toBe(true);
        expect(sent().path).toBe(`${TABLES_PATH}/${table.id}${TABLE_AUCTION_HOLD_SUFFIX}`);
        expect(sent().body).toMatchObject({ version: table.version });
        expect(chairTalk.note).toBe("");
    });

    it("writes the table's note for a step it refused", async () => {
        answerWith(refusal());

        const taken = await auctionIntents(table).step("hold");

        expect(taken).toBe(false);
        expect(chairTalk.note).toBe(words["table.commandFailed"]);
    });

    it("tells the plan it took back and the version its answer brought", async () => {
        answerWith(Response.json({ ...table, version: ANSWERED_VERSION }));

        const set = await auctionIntents(table).plan(null);

        expect(set).toEqual({ takenBack: "limit", version: ANSWERED_VERSION });
        expect(sent().path).toBe(`${TABLES_PATH}/${table.id}${TABLE_AUCTION_PLAN_SUFFIX}`);
        expect(chairTalk.note).toBe("");
    });

    it("writes the table's note for a plan it refused", async () => {
        answerWith(refusal());

        const set = await auctionIntents(table).plan({ kind: "pass" });

        expect(set).toBeNull();
        expect(chairTalk.note).toBe(words["table.commandFailed"]);
    });
});
