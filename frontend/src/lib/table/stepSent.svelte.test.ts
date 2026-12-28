import { afterEach, describe, expect, it, vi } from "vitest";
import { table } from "#lib/result.fixtures.ts";
import { TABLE_CONTINUES_SUFFIX, TABLE_READY_SUFFIX, TABLE_STOP_CONTINUING_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import type { Outcome, Table } from "../../routes/(start)/tables.ts";
import { chairTalk, resetChairTalk } from "./chairTalk.svelte.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent, sendStep, stepIsUnderWay, stepSent } from "./stepSent.svelte.ts";

const SENT_FROM: Table = table(1, {});
const MOVED_ON: Table = { ...SENT_FROM, version: SENT_FROM.version + 1 };

// A command whose answer the test gives when it wants to.
function pending(): { command: Promise<Outcome>; answer: (outcome: Outcome) => void } {
    let answer: (outcome: Outcome) => void = () => {};
    const command = new Promise<Outcome>((resolve) => {
        answer = resolve;
    });
    return { command, answer };
}

afterEach(() => {
    vi.unstubAllGlobals();
    resetStepSent();
    resetChairTalk();
});

describe("the step under way", () => {
    it("keeps the step under way from the tap until the page has the newer version the answer named", async () => {
        const { command, answer } = pending();

        const sending = sendStep(SENT_FROM, command);
        expect(stepIsUnderWay(SENT_FROM)).toBe(true);

        answer({ kind: "table", table: MOVED_ON });
        await sending;
        expect(stepIsUnderWay(SENT_FROM)).toBe(true);
        expect(stepIsUnderWay(MOVED_ON)).toBe(false);
    });

    it("ends the step when the table answered with the version it was sent from, since no newer one comes", async () => {
        await sendStep(SENT_FROM, Promise.resolve<Outcome>({ kind: "table", table: SENT_FROM }));

        expect(stepIsUnderWay(SENT_FROM)).toBe(false);
    });

    it.each<[string, Outcome]>([
        ["an unchanged table", { kind: "table", table: SENT_FROM }],
        ["a refusal", { kind: "failed" }],
    ])("leaves a step sent since alone when a late answer brings %s", async (_name, outcome) => {
        const late = pending();
        const sending = sendStep(SENT_FROM, late.command);
        void sendStep(MOVED_ON, pending().command);

        late.answer(outcome);
        await sending;

        expect(stepIsUnderWay(MOVED_ON)).toBe(true);
    });

    it("ends the step at once when the table refused it, and tells so", async () => {
        await sendStep(SENT_FROM, Promise.resolve<Outcome>({ kind: "failed" }));

        expect(stepIsUnderWay(SENT_FROM)).toBe(false);
        expect(chairTalk.note).not.toBe("");
    });

    it("forgets the step when the page leaves the table", async () => {
        await sendStep(SENT_FROM, Promise.resolve<Outcome>({ kind: "table", table: MOVED_ON }));

        resetStepSent();

        expect(stepSent.fromVersion).toBeNull();
    });

    it("taps Weiter as the ready command of the result's ordinal and keeps the key off until the table moves on", () => {
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(SENT_FROM)));

        surfaceIntents(SENT_FROM).weiter();

        const [path, init] = vi.mocked(fetch).mock.calls[0] as [string, { body: string }];
        expect(path).toBe(`${TABLES_PATH}/${SENT_FROM.id}${TABLE_READY_SUFFIX}`);
        expect(JSON.parse(init.body)).toMatchObject({ ordinal: SENT_FROM.result?.ordinal, series: 1 });
        expect(stepIsUnderWay(SENT_FROM)).toBe(true);
    });

    it.each([
        ["says the standing word", true, TABLE_CONTINUES_SUFFIX],
        ["takes it back", false, TABLE_STOP_CONTINUING_SUFFIX],
    ])("switches „immer weiter“: %s without holding the Weiter key off", (_name, on, suffix) => {
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(SENT_FROM)));

        surfaceIntents(SENT_FROM).always(on);

        expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe(`${TABLES_PATH}/${SENT_FROM.id}${suffix}`);
        expect(stepIsUnderWay(SENT_FROM)).toBe(false);
    });
});
