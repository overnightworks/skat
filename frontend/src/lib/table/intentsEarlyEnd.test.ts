import { afterEach, describe, expect, it, vi } from "vitest";
import { table as dealtTable, EVERY_HAND_DEALT } from "#lib/cues.fixtures.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent } from "./stepSent.svelte.ts";

// The server answers every request with the table.
function answerWith(answer: Table): void {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(answer))),
    );
}

describe("the early-end commands through the intents", () => {
    const table = dealtTable(1, EVERY_HAND_DEALT, { declaring: null });

    afterEach(() => {
        resetStepSent();
        vi.unstubAllGlobals();
    });

    it.each(["giveUp", "shorten", "playOpen", "abort", "answerGiveUp", "answerAbort"] as const)(
        "sends one request for a double tap on %s",
        async (intent) => {
            answerWith(table);
            const tap = surfaceIntents(table).earlyEnd[intent] as (answer?: "agree") => void;

            tap("agree");
            tap("agree");
            await vi.waitFor(() => {
                expect(fetch).toHaveBeenCalled();
            });

            expect(vi.mocked(fetch).mock.calls).toHaveLength(1);
        },
    );
});
