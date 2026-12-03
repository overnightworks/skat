import { afterEach, describe, expect, it, vi } from "vitest";
import { table as dealtTable, EVERY_HAND_DEALT, playing } from "#lib/cues.fixtures.ts";
import { TABLE_KONTRA_SUFFIX, TABLE_NO_WORD_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import type { Hand, Kontra, Table } from "../../routes/(start)/tables.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent } from "./stepSent.svelte.ts";

// A hand in play where the viewer may say Kontra.
function tableWithWord(): Table {
    const dealt = dealtTable(1, EVERY_HAND_DEALT, { declaring: null });
    const kontra: Kontra = {
        said: [],
        factor: 1,
        my_word: "kontra",
        first_card_waits_on: [],
        first_card_declined: [],
        my_word_answered: false,
    };
    return { ...dealt, hand: { ...(dealt.hand as Hand), playing: playing({ kontra }) } };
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
        vi.stubGlobal(
            "fetch",
            vi.fn().mockImplementation(() => Promise.resolve(Response.json(table))),
        );

        surfaceIntents(table).kontra[intent]();
        await vi.waitFor(() => {
            expect(fetch).toHaveBeenCalled();
        });

        expect(sentPaths()).toEqual([`${TABLES_PATH}/${table.id}${suffix}`]);
    });

    it("sends one request for a double tap", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn().mockImplementation(() => Promise.resolve(Response.json(table))),
        );
        const { kontra } = surfaceIntents(table);

        kontra.say();
        kontra.say();
        await vi.waitFor(() => {
            expect(fetch).toHaveBeenCalled();
        });

        expect(sentPaths()).toHaveLength(1);
    });
});
