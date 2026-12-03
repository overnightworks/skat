import { afterEach, describe, expect, it, vi } from "vitest";
import { table as dealtTable, EVERY_HAND_DEALT } from "#lib/cues.fixtures.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent } from "./stepSent.svelte.ts";
import { answerWith } from "./tableAnswer.fixtures.ts";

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
