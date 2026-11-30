import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { table } from "#lib/cues.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Hand, Outcome, Table } from "../../routes/(start)/tables.ts";
import { chairTalk, resetChairTalk, settleQuestion } from "./chairTalk.svelte.ts";
import { surfaceIntents } from "./intents.ts";

const sent = vi.hoisted(() => ({
    sit: vi.fn<(id: string, seat: number) => Promise<Outcome>>(),
    stand: vi.fn<(id: string) => Promise<Outcome>>(),
}));

vi.mock("../../routes/(start)/tables.ts", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../routes/(start)/tables.ts")>()),
    sitDown: (id: string, seat: number) => sent.sit(id, seat),
    standUp: (id: string) => sent.stand(id),
}));

const OPEN = 2;
const AT_TABLE: Outcome = { kind: "table", table: table(1, [10, 10, 10]) };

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
        sent.sit.mockResolvedValue(AT_TABLE);
        sent.stand.mockResolvedValue(AT_TABLE);
    });

    afterEach(() => {
        resetChairTalk();
        vi.useRealTimers();
        vi.clearAllMocks();
    });

    it("sits at once on a tap when no hand waits for a sitter", () => {
        const table = openChairTable(false);

        surfaceIntents(table).sit(OPEN);

        expect(sent.sit).toHaveBeenCalledWith(table.id, OPEN);
        expect(chairTalk.asking).toBeNull();
    });

    it("asks first on a tap while a hand waits, and the yes sits and closes the question", () => {
        const table = openChairTable(true);
        const intents = surfaceIntents(table);

        intents.sit(OPEN);
        expect(chairTalk.asking).toBe(OPEN);
        expect(sent.sit).not.toHaveBeenCalled();

        intents.answer(OPEN);
        expect(sent.sit).toHaveBeenCalledWith(table.id, OPEN);
        expect(chairTalk.asking).toBeNull();
    });

    it("leaves the chair free on the no", () => {
        const intents = surfaceIntents(openChairTable(true));
        intents.sit(OPEN);

        intents.decline();

        expect(chairTalk.asking).toBeNull();
        expect(sent.sit).not.toHaveBeenCalled();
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

        expect(sent.stand).toHaveBeenCalledWith(table.id);
    });

    it("tells who got a taken chair for a moment", async () => {
        sent.sit.mockResolvedValue({ kind: "taken", holder: "Cleo" });

        surfaceIntents(openChairTable(false)).sit(OPEN);
        await vi.advanceTimersByTimeAsync(0);
        expect(chairTalk.taken).toBe("Cleo");
        expect(chairTalk.note).toBe("");

        await vi.advanceTimersByTimeAsync(4000);
        expect(chairTalk.taken).toBeNull();
    });

    it("says a command that could not be sent, and a next command clears the word", async () => {
        sent.stand.mockResolvedValueOnce({ kind: "failed" });
        const intents = surfaceIntents(openChairTable(false));

        intents.stand();
        await vi.advanceTimersByTimeAsync(0);
        expect(chairTalk.note).toBe(words["table.commandFailed"]);

        intents.stand();
        expect(chairTalk.note).toBe("");
    });
});
