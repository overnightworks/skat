import { afterEach, describe, expect, it, vi } from "vitest";
import { table } from "#lib/cues.fixtures.ts";
import {
    TABLE_PUSHING_GRAND_HAND_SUFFIX,
    TABLE_PUSHING_PUSH_SUFFIX,
    TABLE_PUSHING_PUT_BACK_SUFFIX,
    TABLE_PUSHING_TAKE_SUFFIX,
    TABLES_PATH,
} from "#lib/wire.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { resetDeclareTalk } from "./declareTalk.svelte.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent } from "./stepSent.svelte.ts";
import { answerWith } from "./tableAnswer.fixtures.ts";

const ACE: Card = { suit: "herz", rank: "ace" };
const TEN: Card = { suit: "pik", rank: "ten" };

// The path and the JSON body of each request the page sent.
function requests(): { path: string; body: Record<string, unknown> }[] {
    return vi.mocked(fetch).mock.calls.map(([path, init]) => ({
        path: path as string,
        body: JSON.parse((init as { body: string }).body) as Record<string, unknown>,
    }));
}

async function afterSending(): Promise<void> {
    await vi.waitFor(() => {
        expect(fetch).toHaveBeenCalled();
    });
}

describe("the pushing steps through the intents", () => {
    const dealt = table(4, [10, 10, 10]);
    const pathOf = (suffix: string): string => `${TABLES_PATH}/${dealt.id}${suffix}`;

    afterEach(() => {
        resetStepSent();
        resetDeclareTalk();
        vi.unstubAllGlobals();
    });

    it.each([
        ["takes the skat", "take", TABLE_PUSHING_TAKE_SUFFIX],
        ["pushes the skat on", "push", TABLE_PUSHING_PUSH_SUFFIX],
        ["calls a grand hand", "grandHand", TABLE_PUSHING_GRAND_HAND_SUFFIX],
    ] as const)("%s from the table's version", async (_name, intent, suffix) => {
        answerWith(dealt);

        surfaceIntents(dealt).pushing[intent]();
        await afterSending();

        expect(requests()).toMatchObject([{ path: pathOf(suffix), body: { version: dealt.version } }]);
    });

    it("puts back the picked cards", async () => {
        answerWith(dealt);
        const { declaring, pushing } = surfaceIntents(dealt);

        declaring.pick(ACE);
        declaring.pick(TEN);
        pushing.putBack();
        await afterSending();

        expect(requests()).toMatchObject([
            { path: pathOf(TABLE_PUSHING_PUT_BACK_SUFFIX), body: { cards: [ACE, TEN] } },
        ]);
    });

    it("sends one request for a double tap", async () => {
        answerWith(dealt);
        const { pushing } = surfaceIntents(dealt);

        pushing.push();
        pushing.push();
        await afterSending();

        expect(requests()).toHaveLength(1);
    });
});
