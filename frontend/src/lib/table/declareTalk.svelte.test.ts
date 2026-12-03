import { afterEach, describe, expect, it } from "vitest";
import { declaringAt, MIDDLEHAND, table } from "#lib/cues.fixtures.ts";
import { STAGE_TOKENS } from "#lib/wire.ts";
import type { Card, Hand, Table } from "../../routes/(start)/tables.ts";
import { choose, declareTalk, pick, playHand, resetDeclareTalk, settleDeclaring, tick } from "./declareTalk.svelte.ts";

const ACE: Card = { suit: "herz", rank: "ace" };

type DeclarerStage = Exclude<(typeof STAGE_TOKENS)[number], "declared">;

// The viewer is the declarer, at the stage.
function declarerAt(stage: DeclarerStage): Table {
    const dealt = table(1, [10, 10, 10], { declaring: declaringAt(stage) });
    return { ...dealt, chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === MIDDLEHAND })) };
}

function chosenEverything(): void {
    playHand();
    choose("herz");
    tick("schneider");
    pick(ACE);
}

describe("what the declarer has done on her page", () => {
    afterEach(resetDeclareTalk);

    it("takes the Hand step", () => {
        playHand();

        expect(declareTalk.hand).toBe(true);
    });

    it("clears the levels and keeps Hand when a game is chosen", () => {
        playHand();
        choose("herz");
        tick("schneider");

        choose("pik");

        expect(declareTalk).toMatchObject({ hand: true, game: "pik", ticked: [] });
    });

    it("ticks a level of the chosen game", () => {
        choose("herz");

        tick("schneider");

        expect(declareTalk.ticked).toEqual(["schneider"]);
    });

    it("ticks no level before a game is chosen", () => {
        tick("schneider");

        expect(declareTalk.ticked).toEqual([]);
    });

    it("picks a card and puts it back on a second tap", () => {
        pick(ACE);
        expect(declareTalk.picked).toEqual([ACE]);

        pick(ACE);
        expect(declareTalk.picked).toEqual([]);
    });

    it("forgets everything when reset", () => {
        chosenEverything();

        resetDeclareTalk();

        expect(declareTalk).toEqual({ hand: false, game: null, ticked: [], picked: [] });
    });
});

describe("what the declarer chose does not outlive its stage", () => {
    afterEach(resetDeclareTalk);

    it.each([
        ["choosing", { hand: true, game: "herz", ticked: ["schneider"], picked: [] }],
        ["discarding", { hand: false, game: null, ticked: [], picked: [ACE] }],
        ["picked", { hand: false, game: "herz", ticked: ["schneider"], picked: [] }],
    ] as const)("keeps only what %s owns", (stage, kept) => {
        chosenEverything();

        settleDeclaring(declarerAt(stage));

        expect(declareTalk).toEqual(kept);
    });

    it("keeps the picked cards through a Ramsch's put-back and drops them once it is over", () => {
        pick(ACE);
        const dealt = declarerAt("choosing");
        const pushing = (stage: "discarding" | "choosing"): Table => ({
            ...dealt,
            hand: {
                ...(dealt.hand as Hand),
                declaring: null,
                ramsch: true,
                pushing: { turn_seat: MIDDLEHAND, stage, moves: [], factor: 1, put_back_cards: [ACE] },
            },
        });

        settleDeclaring(pushing("discarding"));
        expect(declareTalk.picked).toEqual([ACE]);

        settleDeclaring(pushing("choosing"));
        expect(declareTalk.picked).toEqual([]);
    });

    it("drops everything when the viewer is not the declarer", () => {
        chosenEverything();
        const dealt = declarerAt("choosing");

        settleDeclaring({ ...dealt, chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: false })) });

        expect(declareTalk).toEqual({ hand: false, game: null, ticked: [], picked: [] });
    });

    it("drops everything once the game is declared", () => {
        chosenEverything();
        const dealt = declarerAt("picked");

        settleDeclaring({ ...dealt, hand: { ...(dealt.hand as Hand), declaring: declaringAt("declared") } });

        expect(declareTalk).toEqual({ hand: false, game: null, ticked: [], picked: [] });
    });
});
