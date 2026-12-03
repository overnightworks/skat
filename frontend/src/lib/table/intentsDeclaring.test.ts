import { afterEach, describe, expect, it, vi } from "vitest";
import { declaringAt, MIDDLEHAND, table } from "#lib/cues.fixtures.ts";
import {
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
    TABLES_PATH,
} from "#lib/wire.ts";
import type { Card, Table } from "../../routes/(start)/tables.ts";
import { resetDeclareTalk } from "./declareTalk.svelte.ts";
import { surfaceIntents } from "./intents.ts";
import { resetStepSent } from "./stepSent.svelte.ts";

const ACE: Card = { suit: "herz", rank: "ace" };
const TEN: Card = { suit: "pik", rank: "ten" };

function declarerTable(): Table {
    const dealt = table(4, [10, 10, 10], { declaring: declaringAt("choosing") });
    return { ...dealt, chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === MIDDLEHAND })) };
}

function answerWith(answer: Table): void {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(answer))),
    );
}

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

describe("the declarer's steps through the intents", () => {
    const dealt = declarerTable();
    const pathOf = (suffix: string): string => `${TABLES_PATH}/${dealt.id}${suffix}`;

    afterEach(() => {
        resetStepSent();
        resetDeclareTalk();
        vi.unstubAllGlobals();
    });

    it("takes the skat from the table's version", async () => {
        answerWith(dealt);

        surfaceIntents(dealt).declaring.take();
        await afterSending();

        expect(requests()).toMatchObject([
            { path: pathOf(TABLE_DECLARING_TAKE_SUFFIX), body: { version: dealt.version } },
        ]);
    });

    it("puts back the picked cards", async () => {
        answerWith(dealt);
        const { declaring } = surfaceIntents(dealt);

        declaring.pick(ACE);
        declaring.pick(TEN);
        declaring.putBack();
        await afterSending();

        expect(requests()).toMatchObject([
            { path: pathOf(TABLE_DECLARING_PUT_BACK_SUFFIX), body: { cards: [ACE, TEN] } },
        ]);
    });

    it("declares the chosen game", async () => {
        answerWith(dealt);
        const { declaring } = surfaceIntents(dealt);

        declaring.choose("herz");
        declaring.declare();
        await afterSending();

        expect(requests()).toMatchObject([{ path: pathOf(TABLE_DECLARING_DECLARE_SUFFIX), body: { game: "herz" } }]);
    });

    it("sends nothing when no game is chosen", () => {
        answerWith(dealt);

        surfaceIntents(dealt).declaring.declare();

        expect(fetch).not.toHaveBeenCalled();
    });

    it("sends one request for a double tap", async () => {
        answerWith(dealt);
        const { declaring } = surfaceIntents(dealt);

        declaring.choose("herz");
        declaring.declare();
        declaring.declare();
        await afterSending();

        expect(requests()).toHaveLength(1);
    });
});
