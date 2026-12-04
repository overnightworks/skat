// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MOTION_SETS, type MotionSet } from "#lib/motionSets.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { drawnAt, laidAt, mark, playingOn, startsOff, takeAllAway } from "./anchors.fixtures.ts";
import { dealMoments, type DealReadings } from "./dealMoments.svelte.ts";

const [VIEWER, LEFT, RIGHT] = [0, 1, 2];
const SEVEN: Card = { suit: "karo", rank: "seven" };
const ACE: Card = { suit: "karo", rank: "ace" };

const DECK: Place = { x: 60, y: 250, width: 38, turn: 0 };
const IN_THE_HAND: Place[] = [
    { x: 100, y: 790, width: 74, turn: 0 },
    { x: 150, y: 790, width: 74, turn: 0 },
];
const IN_THE_FAN: Place[] = [
    { x: 250, y: 120, width: 21, turn: 0 },
    { x: 259, y: 120, width: 21, turn: 0 },
];
const ON_THE_FELT: Place[] = [
    { x: 180, y: 370, width: 46, turn: 0 },
    { x: 205, y: 373, width: 46, turn: 0 },
];

const MOVING: MotionSet = MOTION_SETS.verspielt;
type Chairs = ReturnType<DealReadings["chairs"]>;
// The viewer gives, a chair holds two backs beside it, and one lies open, whose cards are no backs.
const CHAIRS: Chairs = [
    { seat: LEFT, mine: false, faceDown: 2, hand: { position: "forehand", dealer: false, cardsLeft: 2 } },
    { seat: RIGHT, mine: false, faceDown: null, hand: { position: "middlehand", dealer: false, cardsLeft: 2 } },
    { seat: VIEWER, mine: true, faceDown: null, hand: { position: "rearhand", dealer: true, cardsLeft: 2 } },
];
const BETWEEN_HANDS: Chairs = CHAIRS.map((chair) => ({ ...chair, faceDown: null, hand: null }));

type Pieces = ReturnType<typeof laidAt>;
const off = (from: Place, to: Place): number[] => [from.x - to.x, from.y - to.y];

describe("the deal's moment", () => {
    let dealing = $state(false);
    let motion = $state.raw<MotionSet | undefined>(MOVING);
    let game = $state<string | null>("a game");
    let chairs = $state.raw(CHAIRS);
    let ended = 0;
    let left = 0;
    let stop: (() => void) | undefined;

    function start(): void {
        stop = $effect.root(() => {
            dealMoments({
                dealing: () => dealing,
                motion: () => motion,
                game: () => game,
                chairs: () => chairs,
                own: () => [SEVEN, ACE],
                skat: () => ON_THE_FELT.length,
                end: () => {
                    ended += 1;
                },
                leaves: () => {
                    left += 1;
                },
            });
        });
        flushSync();
    }

    // The stage deals the game the page shows, as a `dealt` cue makes it.
    function deals(): void {
        dealing = true;
        flushSync();
    }

    // The table as a look draws it dealt: the viewer's two cards, the two backs of the chair to the left and the skat.
    function drawnDealt(): { own: Pieces[]; backs: Pieces[]; skat: Pieces[] } {
        return {
            own: [SEVEN, ACE].map((card, index) => laidAt({ role: "held", card }, IN_THE_HAND[index] as Place)),
            backs: IN_THE_FAN.map((place, index) => laidAt({ role: "back", seat: LEFT, index }, place)),
            skat: ON_THE_FELT.map((place, index) => laidAt({ role: "skat", index }, place)),
        };
    }

    const everyPieceOf = ({ own, backs, skat }: ReturnType<typeof drawnDealt>): Pieces[] => [...own, ...backs, ...skat];

    beforeEach(() => {
        [dealing, motion, game, chairs, ended, left] = [false, MOVING, "a game", CHAIRS, 0, 0];
    });

    afterEach(() => {
        stop?.();
        takeAllAway();
    });

    it("flies every card the look drew from the deck to where it rests, each once", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();

        deals();
        flushSync();

        const rests = [...IN_THE_HAND, ...IN_THE_FAN, ...ON_THE_FELT];
        expect(everyPieceOf(drawn).map(({ card }) => card.playing.length)).toEqual(rests.map(() => 1));
        expect(everyPieceOf(drawn).map(({ card }) => startsOff(card))).toEqual(rests.map((place) => off(DECK, place)));
    });

    it("turns only the viewer's own cards over, whose backs it plays too", () => {
        const { own, backs, skat } = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();

        deals();

        expect(own.map(({ rear }) => rear.playing.length)).toEqual([1, 1]);
        expect([...backs, ...skat].flatMap(({ rear }) => rear.playing)).toEqual([]);
    });

    it("waits for the look to draw the deck, then deals", () => {
        const drawn = drawnDealt();
        start();

        deals();
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);

        mark(drawnAt(DECK), { role: "deck" });
        flushSync();
        expect(playingOn(...everyPieceOf(drawn))).not.toEqual([]);
    });

    it("tells the stage that the cards leave the deck once it deals them", () => {
        drawnDealt();
        start();

        deals();
        expect(left).toBe(0);

        mark(drawnAt(DECK), { role: "deck" });
        flushSync();
        expect(left).toBe(1);
    });

    it("lets a card lie at once that no look has drawn when the deal starts", () => {
        const first = laidAt({ role: "held", card: SEVEN }, IN_THE_HAND[0] as Place);
        mark(drawnAt(DECK), { role: "deck" });
        start();

        deals();
        const late = laidAt({ role: "held", card: ACE }, IN_THE_HAND[1] as Place);
        flushSync();

        expect(first.card.playing).toHaveLength(1);
        expect(playingOn(late)).toEqual([]);
    });

    it("lets every card rest once the stage deals no more", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        dealing = false;
        flushSync();

        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
    });

    it("lets every card rest once the stage moves in no set, and deals nothing in none", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        motion = undefined;
        flushSync();
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);

        dealing = false;
        flushSync();
        deals();
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
    });

    it("deals nothing while no hand runs", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        [game, chairs] = [null, BETWEEN_HANDS];
        start();

        deals();

        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
        expect(ended).toBe(0);
    });

    it("deals only the skat to chairs that hold no hand", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        chairs = BETWEEN_HANDS;
        start();

        deals();

        expect(playingOn(...drawn.own, ...drawn.backs)).toEqual([]);
        expect(drawn.skat.map(({ card }) => card.playing.length)).toEqual([1, 1]);
    });

    it("plays nothing on a table it finds in its deal, and ends that deal", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        dealing = true;

        start();

        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
        expect(ended).toBe(1);
    });

    it("deals the next game anew when it is dealt while the deal before it is on", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        game = "the next game";
        flushSync();

        expect(everyPieceOf(drawn).map(({ card }) => card.playing.length)).toEqual(everyPieceOf(drawn).map(() => 1));
    });
});
