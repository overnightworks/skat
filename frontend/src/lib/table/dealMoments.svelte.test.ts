// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { watchDeviceMotion } from "#lib/deviceMotion.svelte.ts";
import { MOTION_SETS, type MotionSet } from "#lib/motionSets.ts";
import { loadSettings } from "#lib/settings.svelte.ts";
import {
    dealHoldsTheKeys,
    dealLeavesTheDeck,
    dealStep,
    endDealing,
    isDealing,
    motionOnStage,
    receiveOnStage,
    resetStage,
} from "#lib/stage.svelte.ts";
import { stepsEndAfter } from "#lib/takt/deal.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card, Table } from "../../routes/(start)/tables.ts";
import { drawnAt, endsOff, laidAt, mark, playingOn, startsOff, takeAllAway, type Played } from "./anchors.fixtures.ts";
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

// The one set turns the viewer's own cards over in a wave after their flights, the other flies them flat.
const [MOVING, FLAT]: MotionSet[] = [MOTION_SETS.verspielt, MOTION_SETS.dezent];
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
// A play that holds its piece unseen where it rests, and moves nothing.
const hides = ({ frames, stays }: Played): boolean =>
    stays && frames.every((frame) => frame.opacity === 0 && frame.transform === undefined);
const moves = ({ frames }: Played): boolean => frames.every((frame) => frame.transform !== undefined);

describe("the deal's moment", () => {
    let dealing = $state(false);
    let motion = $state.raw<MotionSet | undefined>(MOVING);
    let game = $state<string | null>("a game");
    let chairs = $state.raw(CHAIRS);
    let ended = 0;
    let left = 0;
    let stop: (() => void) | undefined;

    // The moment on a page whose stage the test stands in for, but for what `ofTheStage` reads of a real one.
    function start(ofTheStage: Partial<DealReadings> = {}): void {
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
                ...ofTheStage,
            });
        });
        flushSync();
    }

    // The stage deals the game the page shows, as a `dealt` cue makes it, and the page draws the hand in this frame.
    function deals(): void {
        dealing = true;
        flushSync();
    }

    // The page draws on until `count` waits of `afterTheFrame` have ended, one after another. A wait takes two rounds
    // of frame callbacks: the frame being drawn and the next when it starts outside a callback, the next two frames
    // when it starts inside one, as the wave's does.
    function drawsFrames(count = 1): void {
        for (let round = 0; round < 2 * count; round += 1) vi.advanceTimersToNextFrame();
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
        vi.useFakeTimers();
        [dealing, motion, game, chairs, ended, left] = [false, MOVING, "a game", CHAIRS, 0, 0];
    });

    afterEach(() => {
        stop?.();
        takeAllAway();
        vi.useRealTimers();
    });

    it("hides every card where it rests in the frame that draws the hand, and plays no flight in it", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();

        deals();

        expect(everyPieceOf(drawn).map(({ card }) => card.playing.map(hides))).toEqual(
            everyPieceOf(drawn).map(() => [true]),
        );
        expect(everyPieceOf(drawn).flatMap(({ rear }) => rear.playing)).toEqual([]);
    });

    it("flies every card the look drew from the deck one frame later, each once, and hides none any more", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        drawsFrames();

        const rests = [...IN_THE_HAND, ...IN_THE_FAN, ...ON_THE_FELT];
        expect(everyPieceOf(drawn).map(({ card }) => card.playing.map(moves))).toEqual(rests.map(() => [true]));
        expect(everyPieceOf(drawn).map(({ card }) => startsOff(card))).toEqual(rests.map((place) => off(DECK, place)));
    });

    it("ends the hold on each card alone as the cards fly, so what else plays on a card plays on", () => {
        const { own } = drawnDealt();
        const [first] = own as [Pieces, Pieces];
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();
        first.card.animate([{ opacity: 1 }], { duration: 1 });
        const [, another] = first.card.playing;

        drawsFrames();

        expect(first.card.ended.map(hides)).toEqual([true]);
        expect(first.card.playing).toContain(another);
    });

    it("measures every place while all the holds still stand, so none is read after a hold has ended", () => {
        const drawn = everyPieceOf(drawnDealt());
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();
        const heldAtEachReading: number[] = [];
        for (const { rests } of drawn) {
            const box = rests.getBoundingClientRect();
            rests.getBoundingClientRect = () => {
                heldAtEachReading.push(drawn.filter(({ card }) => card.playing.some(hides)).length);
                return box;
            };
        }

        drawsFrames();

        expect(new Set(heldAtEachReading)).toEqual(new Set([drawn.length]));
    });

    it("turns only the viewer's own cards over, whose backs it plays too", () => {
        const { own, backs, skat } = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        drawsFrames();

        expect(own.map(({ rear }) => rear.playing.length)).toEqual([1, 1]);
        expect([...backs, ...skat].flatMap(({ rear }) => rear.playing)).toEqual([]);
    });

    it("plays the wave and the sort on the own cards after the flights, under which they stay", () => {
        const { own, backs, skat } = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        drawsFrames(2);

        expect(own.map(({ card, rear }) => [card.playing.length, rear.playing.length])).toEqual(own.map(() => [2, 2]));
        expect(own.flatMap(({ card }) => card.playing.map(({ stays }) => stays))).toEqual([true, true, true, true]);
        expect([...backs, ...skat].map(({ card }) => card.playing.length)).toEqual([1, 1, 1, 1]);
    });

    it("flies each own card to the place the game mixes it into, from where the sort brings it to its own", () => {
        const { own } = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        // This game's seed mixes the viewer's two cards, so each lands where the other rests.
        game = "a game that mixes";
        start();
        deals();

        drawsFrames(2);

        const [seven, ace] = IN_THE_HAND as [Place, Place];
        expect(own.map(({ card }) => card.playing.map(endsOff))).toEqual([
            [off(ace, seven), off(seven, seven)],
            [off(seven, ace), off(ace, ace)],
        ]);
    });

    it("plays no wave in a set that turns no card over", () => {
        const { own } = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        motion = FLAT;
        start();
        deals();

        drawsFrames(2);

        expect(own.map(({ card, rear }) => [card.playing.length, rear.playing.length])).toEqual(own.map(() => [1, 1]));
    });

    it("waits for the look to draw the deck, then deals", () => {
        const drawn = drawnDealt();
        start();

        deals();
        drawsFrames(2);
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);

        mark(drawnAt(DECK), { role: "deck" });
        flushSync();
        drawsFrames();
        expect(everyPieceOf(drawn).map(({ card }) => card.playing.map(moves))).toEqual(
            everyPieceOf(drawn).map(() => [true]),
        );
    });

    it.each([
        { set: MOVING, played: "its wave", frames: 2 },
        { set: FLAT, played: "its flights", frames: 1 },
    ])("tells the stage in $set.id that the cards leave the deck once it has played $played", ({ set, frames }) => {
        drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        motion = set;
        start();
        deals();

        drawsFrames(frames - 1);
        expect(left).toBe(0);

        drawsFrames();
        expect(left).toBe(1);
    });

    it("lets a card lie at once that no look has drawn when the cards fly", () => {
        const drawn = laidAt({ role: "skat", index: 0 }, ON_THE_FELT[0] as Place);
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();
        drawsFrames();

        const late = laidAt({ role: "skat", index: 1 }, ON_THE_FELT[1] as Place);
        drawsFrames();

        expect(drawn.card.playing.map(moves)).toEqual([true]);
        expect(playingOn(late)).toEqual([]);
    });

    it.each([
        { frame: "the frame that draws the hand", frames: 0 },
        { frame: "the frame that plays the flights", frames: 1 },
        { frame: "the frame that plays the wave", frames: 2 },
    ])("leaves nothing playing, hidden or waiting when the stage deals no more in $frame", ({ frames }) => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();
        drawsFrames(frames);
        const leftBefore = left;

        dealing = false;
        flushSync();
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);

        drawsFrames(2);
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
        expect(left).toBe(leftBefore);
    });

    it("plays nothing once the surface is taken down before the cards fly", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();

        stop?.();
        drawsFrames(2);

        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
        expect(left).toBe(0);
    });

    it("lets every card rest once the stage moves in no set, and deals nothing in none", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();
        drawsFrames();

        motion = undefined;
        flushSync();
        drawsFrames(2);
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);

        dealing = false;
        flushSync();
        deals();
        drawsFrames(2);
        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
    });

    it("deals nothing while no hand runs", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        [game, chairs] = [null, BETWEEN_HANDS];
        start();

        deals();
        drawsFrames(2);

        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
        expect(ended).toBe(0);
    });

    it("deals only the skat to chairs that hold no hand", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        chairs = BETWEEN_HANDS;
        start();

        deals();
        drawsFrames(2);

        expect(playingOn(...drawn.own, ...drawn.backs)).toEqual([]);
        expect(drawn.skat.map(({ card }) => card.playing.length)).toEqual([1, 1]);
    });

    it("plays nothing on a table it finds in its deal, and ends that deal", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        dealing = true;

        start();
        drawsFrames(2);

        expect(playingOn(...everyPieceOf(drawn))).toEqual([]);
        expect(ended).toBe(1);
    });

    it("deals the next game anew when it is dealt while the deal before it is on", () => {
        const drawn = drawnDealt();
        mark(drawnAt(DECK), { role: "deck" });
        start();
        deals();
        drawsFrames(2);

        game = "the next game";
        flushSync();
        drawsFrames();

        expect(everyPieceOf(drawn).map(({ card }) => card.playing.map(moves))).toEqual(
            everyPieceOf(drawn).map(() => [true]),
        );
    });

    describe("on the page's stage", () => {
        beforeEach(() => {
            vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: vi.fn() }));
            watchDeviceMotion();
            loadSettings();
            resetStage();
        });

        afterEach(() => {
            resetStage();
            vi.unstubAllGlobals();
        });

        it("lets the stage deal no step until flights that start late leave the deck, then each once in order", () => {
            const drawn = drawnDealt();
            start({ dealing: dealHoldsTheKeys, motion: motionOnStage, end: endDealing, leaves: dealLeavesTheDeck });
            receiveOnStage({ hand: null } as unknown as Table, [{ kind: "dealt" }]);
            flushSync();
            // The look is slow to draw the deck: counted from the deal's cue, its first step would be over by now.
            const [firstStepOver] = stepsEndAfter(motionOnStage() as MotionSet) as [number];
            vi.advanceTimersByTime(Math.ceil(firstStepOver * 1000));
            const beforeTheFlights = [isDealing(), dealStep(), playingOn(...everyPieceOf(drawn)).length];

            mark(drawnAt(DECK), { role: "deck" });
            flushSync();
            const dealt: (number | null)[] = [];
            while (isDealing()) {
                if (dealStep() !== dealt.at(-1)) dealt.push(dealStep());
                vi.advanceTimersToNextTimer();
                flushSync();
            }

            expect(beforeTheFlights).toEqual([true, null, 0]);
            // The set a page moves in unasked deals with a wave, during which every step is dealt.
            expect(dealt).toEqual([null, 0, 1, 2, 3, 4]);
        });
    });
});
