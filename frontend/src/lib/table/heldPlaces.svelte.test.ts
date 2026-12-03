// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { declaringAt, EVERY_HAND_DEALT, table } from "#lib/cues.fixtures.ts";
import { seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { drawnAt, mark, takeAllAway } from "./anchors.fixtures.ts";
import { gameDealtAt, heldPlaces, type HeldCards, type PlacesBefore } from "./heldPlaces.svelte.ts";

const SEVEN: Card = { suit: "karo", rank: "seven" };
const ACE: Card = { suit: "karo", rank: "ace" };
const TEN: Card = { suit: "herz", rank: "ten" };

const LEFT_IN_THE_HAND: Place = { x: 160, y: 700, width: 84, turn: 0 };
const RIGHT_IN_THE_HAND: Place = { x: 240, y: 700, width: 84, turn: 0 };
const MIDDLE_OF_THE_HAND: Place = { x: 200, y: 700, width: 84, turn: 0 };
const SKAT: Place[] = [
    { x: 180, y: 370, width: 46, turn: 0 },
    { x: 205, y: 373, width: 46, turn: 0 },
];

// Cards, each with the place a look draws it at.
type Placed = readonly (readonly [Card, Place])[];

const GAME = "a game";
const NEXT_GAME = "the game after it";

describe("the game dealt at a table", () => {
    const dealt = { ...table(1, EVERY_HAND_DEALT, { declaring: null }), series: seriesAt() };

    it("is one game from the deal through the declaring to the play", () => {
        const declaring = { ...table(2, [12, 10, 10], { declaring: declaringAt("choosing") }), series: seriesAt() };
        const played = { ...table(3, [9, 9, 9], { current: [] }), series: seriesAt() };

        expect(gameDealtAt(dealt)).not.toBeNull();
        expect([gameDealtAt(declaring), gameDealtAt(played)]).toEqual([gameDealtAt(dealt), gameDealtAt(dealt)]);
    });

    it("is another game once the next is dealt", () => {
        const next = { ...dealt, series: seriesAt({ game_number: seriesAt().game_number + 1 }) };

        expect(gameDealtAt(next)).not.toBe(gameDealtAt(dealt));
    });

    it("is none while no hand runs, with or without a series", () => {
        expect([gameDealtAt(tableBetweenGames(1, seriesAt())), gameDealtAt(tableBetweenGames(1, null))]).toEqual([
            null,
            null,
        ]);
    });
});

describe("the memory of held places", () => {
    let held = $state.raw<HeldCards>({ game: null, own: [], open: [], skat: 0 });
    let places: PlacesBefore;
    let stop: () => void;

    beforeEach(() => {
        held = { game: null, own: [], open: [], skat: 0 };
        stop = $effect.root(() => {
            places = heldPlaces(() => held);
        });
    });

    afterEach(() => {
        stop();
        takeAllAway();
    });

    // A table arrives that names `own` as the viewer's cards held in `game`, `skat` as the skat's places on the felt and
    // `open` as the cards another hand holds open, and then a look draws each at its place: the memory hears of the
    // table while the drawing before it still stands.
    function draw(game: string | null, own: Placed, skat: readonly Place[] = [], open: Placed = []): void {
        held = { game, own: own.map(([card]) => card), open: open.map(([card]) => card), skat: skat.length };
        flushSync();
        takeAllAway();
        for (const [card, place] of [...own, ...open]) mark(drawnAt(place), { role: "held", card });
        skat.forEach((place, index) => mark(drawnAt(place), { role: "skat", index }));
    }

    it.each<{ change: string; after: Placed }>([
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

        expect(places.held(SEVEN)).toEqual(LEFT_IN_THE_HAND);
        expect(places.held(ACE)).toEqual(RIGHT_IN_THE_HAND);
    });

    it("answers where a card stood that another hand held open, as it does for the viewer's own", () => {
        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]], [], [[ACE, RIGHT_IN_THE_HAND]]);

        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]]);

        expect(places.held(ACE)).toEqual(RIGHT_IN_THE_HAND);
    });

    it("keeps its answer while the held cards stay as they are, however often their table arrives", () => {
        draw(GAME, [
            [SEVEN, LEFT_IN_THE_HAND],
            [ACE, RIGHT_IN_THE_HAND],
        ]);
        draw(GAME, [[ACE, MIDDLE_OF_THE_HAND]]);

        draw(GAME, [[ACE, LEFT_IN_THE_HAND]]);

        expect(places.held(SEVEN)).toEqual(LEFT_IN_THE_HAND);
        expect(places.held(ACE)).toEqual(RIGHT_IN_THE_HAND);
    });

    it("answers where each card of the skat lay before the drawing that took the skat from the felt", () => {
        draw(GAME, [[SEVEN, MIDDLE_OF_THE_HAND]], SKAT);

        draw(GAME, [
            [SEVEN, LEFT_IN_THE_HAND],
            [ACE, RIGHT_IN_THE_HAND],
        ]);

        expect([places.skat(0), places.skat(1)]).toEqual(SKAT);
        expect(places.held(SEVEN)).toEqual(MIDDLE_OF_THE_HAND);
    });

    it("answers nothing for a card of the skat that did not lie on the felt", () => {
        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]]);

        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]], SKAT);

        expect(places.skat(0)).toBeUndefined();
    });

    it("answers nothing for a card the page never drew held", () => {
        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]]);

        draw(GAME, []);

        expect(places.held(ACE)).toBeUndefined();
    });

    it("answers nothing for a held card no look marked", () => {
        draw(GAME, [[SEVEN, LEFT_IN_THE_HAND]]);
        takeAllAway();

        draw(GAME, []);

        expect(places.held(SEVEN)).toBeUndefined();
    });

    it.each([
        { what: "the cards of the game before, as after a deal", before: GAME, now: NEXT_GAME },
        { what: "the cards held while no game was played", before: null, now: null },
        { what: "the cards held before a game was played", before: null, now: GAME },
    ])("forgets $what", ({ before, now }) => {
        draw(before, [[SEVEN, LEFT_IN_THE_HAND]]);

        draw(now, []);

        expect(places.held(SEVEN)).toBeUndefined();
    });

    it("forgets the skat of the game before", () => {
        draw(GAME, [], SKAT);

        draw(NEXT_GAME, []);

        expect(places.skat(0)).toBeUndefined();
    });
});
