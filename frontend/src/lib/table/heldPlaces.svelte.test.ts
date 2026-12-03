// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { drawnAt, mark, takeAllAway } from "./anchors.fixtures.ts";
import { heldPlaces, type HeldCards, type HeldPlaceBefore } from "./heldPlaces.svelte.ts";

const SEVEN: Card = { suit: "karo", rank: "seven" };
const ACE: Card = { suit: "karo", rank: "ace" };
const TEN: Card = { suit: "herz", rank: "ten" };

const LEFT_IN_THE_HAND: Place = { x: 160, y: 700, width: 84, turn: 0 };
const RIGHT_IN_THE_HAND: Place = { x: 240, y: 700, width: 84, turn: 0 };
const MIDDLE_OF_THE_HAND: Place = { x: 200, y: 700, width: 84, turn: 0 };

const GAME = "a game";
const NEXT_GAME = "the game after it";

describe("the memory of held places", () => {
    let held = $state.raw<HeldCards>({ game: null, cards: [] });
    let placeBefore: HeldPlaceBefore;
    let stop: () => void;

    beforeEach(() => {
        held = { game: null, cards: [] };
        stop = $effect.root(() => {
            placeBefore = heldPlaces(() => held);
        });
    });

    afterEach(() => {
        stop();
        takeAllAway();
    });

    // A table arrives that names `drawn` as the cards held in `game`, and then a look draws each at its place: the
    // memory hears of the table while the drawing before it still stands.
    function draw(game: string | null, drawn: readonly (readonly [Card, Place])[]): void {
        held = { game, cards: drawn.map(([card]) => card) };
        flushSync();
        takeAllAway();
        for (const [card, place] of drawn) mark(drawnAt(place), { role: "held", card });
    }

    it.each<{ change: string; after: readonly (readonly [Card, Place])[] }>([
        { change: "took a card from them", after: [[ACE, MIDDLE_OF_THE_HAND]] },
        {
            change: "put another card in a card's stead",
            after: [
                [ACE, LEFT_IN_THE_HAND],
                [TEN, RIGHT_IN_THE_HAND],
            ],
        },
    ])("answers where each held card stood before the drawing that $change", ({ after }) => {
        draw(GAME, [
            [SEVEN, LEFT_IN_THE_HAND],
            [ACE, RIGHT_IN_THE_HAND],
        ]);

        draw(GAME, after);

        expect(placeBefore(SEVEN)).toEqual(LEFT_IN_THE_HAND);
        expect(placeBefore(ACE)).toEqual(RIGHT_IN_THE_HAND);
    });

    it("keeps its answer while the held cards stay as they are, however often their table arrives", () => {
        draw(GAME, [
            [SEVEN, LEFT_IN_THE_HAND],
            [ACE, RIGHT_IN_THE_HAND],
        ]);
        draw(GAME, [[ACE, MIDDLE_OF_THE_HAND]]);

        draw(GAME, [[ACE, LEFT_IN_THE_HAND]]);

        expect(placeBefore(SEVEN)).toEqual(LEFT_IN_THE_HAND);
        expect(placeBefore(ACE)).toEqual(RIGHT_IN_THE_HAND);
    });

    it("answers nothing for a card the page never drew held", () => {
        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]]);

        draw(GAME, []);

        expect(placeBefore(ACE)).toBeUndefined();
    });

    it("answers nothing for a held card no look marked", () => {
        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]]);
        takeAllAway();

        draw(GAME, []);

        expect(placeBefore(SEVEN)).toBeUndefined();
    });

    it.each([
        { what: "the cards of the game before, as after a deal", before: GAME, now: NEXT_GAME },
        { what: "the cards held while no game was played", before: null, now: null },
        { what: "the cards held before a game was played", before: null, now: GAME },
    ])("forgets $what", ({ before, now }) => {
        draw(before, [[SEVEN, LEFT_IN_THE_HAND]]);

        draw(now, []);

        expect(placeBefore(SEVEN)).toBeUndefined();
    });
});
