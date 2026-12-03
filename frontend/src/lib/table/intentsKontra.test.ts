import { afterEach, describe, expect, it, vi } from "vitest";
import { table as dealtTable, EVERY_HAND_DEALT, kontraWith } from "#lib/cues.fixtures.ts";
import { TABLE_KONTRA_SUFFIX, TABLE_NO_WORD_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent } from "./stepSent.svelte.ts";

// A hand in play where the viewer may say Kontra.
function tableWithWord(): Table {
    return dealtTable(1, EVERY_HAND_DEALT, { declaring: null, kontra: kontraWith({ my_word: "kontra" }) });
}

// The server answers every request with the table.
function answerWith(answer: Table): void {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(answer))),
    );
}

function sentPaths(): string[] {
    return vi.mocked(fetch).mock.calls.map(([path]) => path as string);
}

describe("the Kontra commands through the intents", () => {
    const table = tableWithWord();

    afterEach(() => {
        resetStepSent();
        vi.unstubAllGlobals();
    });

    it.each([
        ["says the word the table offers", "say", TABLE_KONTRA_SUFFIX],
        ["says no word", "decline", TABLE_NO_WORD_SUFFIX],
    ] as const)("%s", async (_name, intent, suffix) => {
        answerWith(table);

        surfaceIntents(table).kontra[intent]();
        await vi.waitFor(() => {
            expect(fetch).toHaveBeenCalled();
        });

        expect(sentPaths()).toEqual([`${TABLES_PATH}/${table.id}${suffix}`]);
    });

    it("sends one request for a double tap", async () => {
        answerWith(table);
        const { kontra } = surfaceIntents(table);

        kontra.say();
        kontra.say();
        await vi.waitFor(() => {
            expect(fetch).toHaveBeenCalled();
        });

        expect(sentPaths()).toHaveLength(1);
    });
});
