// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MOTION_SETS, type MotionSet } from "#lib/motionSets.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { drawnAt, laidAt, mark, takeAllAway, type Drawn, type Played } from "./anchors.fixtures.ts";
import type { Anchor } from "./anchors.ts";
import { cardLetGo, letGoPlaceOf } from "./letGo.ts";
import type { FeltCard, TrickScene } from "./trick.ts";
import { trickMoments } from "./trickMoments.svelte.ts";

const [LEFT, RIGHT, NEAR] = [1, 2, 3];
const SEVEN: Card = { suit: "karo", rank: "seven" };
const ACE: Card = { suit: "karo", rank: "ace" };
const TEN: Card = { suit: "herz", rank: "ten" };

const SLOT: Place = { x: 100, y: 200, width: 64, turn: 0 };
const OTHER_SLOTS: Place[] = [
    { x: 300, y: 200, width: 64, turn: 0 },
    { x: 200, y: 320, width: 64, turn: 0 },
];
const BACKS: Place = { x: 40, y: 60, width: 21, turn: 0 };
const OWN_HAND: Place = { x: 200, y: 700, width: 84, turn: 0 };
const LET_GO: Place = { x: 260, y: 640, width: 84, turn: 0 };
const PILE: Place = { x: 40, y: 120, width: 18, turn: 0 };

const MOVING: MotionSet = MOTION_SETS.dezent;
const TURNING_OVER: MotionSet = { ...MOVING, land: { ...MOVING.land, flips: true } };

const slotOf = (seat: number): Anchor => ({ role: "trick-slot", seat });
const backsOf = (seat: number): Anchor => ({ role: "backs", seat });
const TOP: Anchor = { role: "pile", seat: LEFT };

const laid = (seat: number, card: Card, about: Partial<FeltCard> = {}): FeltCard => ({
    card,
    seat,
    slot: "left",
    name: "",
    initial: "",
    face: "",
    lie: { x: 0, y: 0, turn: 0 },
    mine: false,
    takes: false,
    ...about,
});
const trickOf = (...cards: FeltCard[]): TrickScene => ({
    name: "",
    cards,
    seed: "a game",
    sign: null,
    forYou: null,
    piles: new Map(),
});
// A finished trick the left seat took.
const finished = (): TrickScene => trickOf(laid(LEFT, SEVEN, { takes: true }), laid(RIGHT, ACE), laid(NEAR, TEN));

const playingOn = (...drawn: Record<string, Drawn>[]): Played[] =>
    drawn.flatMap((each) => Object.values(each)).flatMap(({ playing }) => playing);
// How far across and down the page a played part starts off the place it rests at.
const startsOff = (played: Played | undefined): number[] =>
    [...String(played?.frames[0]?.transform).matchAll(/-?\d+(?:\.\d+)?/g)].slice(0, 2).map(Number);

describe("the trick's moments", () => {
    let trick = $state.raw<TrickScene | null>(null);
    let played = $state.raw<Card[]>([]);
    let takingSeat = $state<number | null>(null);
    let sweepingTo = $state<number | null>(null);
    let motion = $state.raw<MotionSet | undefined>(MOVING);
    let stop: () => void;

    beforeEach(() => {
        trick = null;
        played = [];
        takingSeat = null;
        sweepingTo = null;
        motion = MOVING;
        stop = $effect.root(() => {
            trickMoments({
                trick: () => trick,
                playedThisHand: () => played,
                takingSeat: () => takingSeat,
                sweepingTo: () => sweepingTo,
                motion: () => motion,
            });
        });
    });

    afterEach(() => {
        stop();
        takeAllAway();
        // A card let go that no landing took would leave from that place in the next case.
        letGoPlaceOf(SEVEN);
    });

    // A table arrives that shows `cards` on the felt, all of which the page saw played.
    function seePlayed(...cards: FeltCard[]): void {
        played = cards.map(({ card }) => card);
        trick = trickOf(...cards);
        flushSync();
    }

    // A look takes a mark away and makes it again on the same element, as it may while it draws a table anew.
    function markAgain(element: Element, anchor: Anchor): void {
        mark(element, anchor)();
        flushSync();
        mark(element, anchor);
        flushSync();
    }

    // The three slots of a trick as a look draws them, the left seat's first.
    function slotsDrawn(): ReturnType<typeof laidAt>[] {
        const others = [RIGHT, NEAR].map((seat, at) => laidAt(slotOf(seat), OTHER_SLOTS[at] as Place));
        return [laidAt(slotOf(LEFT), SLOT), ...others];
    }

    // The finished trick lies on the felt of a page that saw none of its cards played.
    function finishedTrickDrawn(): ReturnType<typeof laidAt>[] {
        const slots = slotsDrawn();
        trick = finished();
        flushSync();
        return slots;
    }

    describe("the landing", () => {
        it("throws a card the page saw played onto its slot once, however often its table arrives", () => {
            mark(drawnAt(BACKS), backsOf(LEFT));
            const slot = laidAt(slotOf(LEFT), SLOT);

            seePlayed(laid(LEFT, SEVEN));
            seePlayed(laid(LEFT, SEVEN));

            expect(slot.card.playing).toEqual([expect.objectContaining({ stays: false })]);
        });

        it("throws a card whose slot the look marks after its table arrived", () => {
            mark(drawnAt(BACKS), backsOf(LEFT));
            seePlayed(laid(LEFT, SEVEN));

            const slot = laidAt(slotOf(LEFT), SLOT);
            flushSync();

            expect(slot.card.playing).toHaveLength(1);
        });

        it("lets a card lie at once that the page did not see played, as after a reload", () => {
            mark(drawnAt(BACKS), backsOf(LEFT));
            const slot = laidAt(slotOf(LEFT), SLOT);

            trick = trickOf(laid(LEFT, SEVEN));
            flushSync();

            expect(playingOn(slot)).toEqual([]);
        });

        it("lets a card lie at once that has no place to leave from", () => {
            const slot = laidAt(slotOf(LEFT), SLOT);

            seePlayed(laid(LEFT, SEVEN));

            expect(playingOn(slot)).toEqual([]);
        });

        it("does not throw a card again whose mark returns", () => {
            mark(drawnAt(BACKS), backsOf(LEFT));
            const slot = laidAt(slotOf(LEFT), SLOT);
            seePlayed(laid(LEFT, SEVEN));

            markAgain(slot.rests, slotOf(LEFT));

            expect(slot.card.playing).toHaveLength(1);
        });

        it("lands the card the taker leads as its trick leaves the felt", () => {
            const lead: Card = { suit: "pik", rank: "king" };
            finishedTrickDrawn();
            mark(drawnAt(PILE), TOP);
            takingSeat = LEFT;
            sweepingTo = LEFT;
            flushSync();

            takeAllAway();
            mark(drawnAt(BACKS), backsOf(LEFT));
            const slot = laidAt(slotOf(LEFT), SLOT);
            takingSeat = null;
            sweepingTo = null;
            seePlayed(laid(LEFT, lead));

            expect(slot.card.playing).toEqual([expect.objectContaining({ stays: false })]);
        });

        it.each([
            {
                from: "where the own hand let it go",
                mine: true,
                leaves: LET_GO,
                arrange: () => {
                    mark(drawnAt(OWN_HAND), { role: "own-hand" });
                    cardLetGo(SEVEN, drawnAt(LET_GO));
                },
            },
            {
                from: "the own hand when no hand of this page let it go",
                mine: true,
                leaves: OWN_HAND,
                arrange: () => mark(drawnAt(OWN_HAND), { role: "own-hand" }),
            },
            {
                from: "the cards its chair holds hidden",
                mine: false,
                leaves: BACKS,
                arrange: () => mark(drawnAt(BACKS), backsOf(LEFT)),
            },
        ])("lets a card leave from $from", ({ mine, leaves, arrange }) => {
            arrange();
            const slot = laidAt(slotOf(LEFT), SLOT);

            seePlayed(laid(LEFT, SEVEN, { mine }));

            expect(startsOff(slot.card.playing[0])).toEqual([leaves.x - SLOT.x, leaves.y - SLOT.y]);
        });

        it.each([
            { hand: "a hidden hand", mine: false, back: "shows", shown: 1 },
            { hand: "the viewer's own hand", mine: true, back: "hides", shown: 0 },
        ])("$back the back of a card as it leaves $hand, in a set that turns cards over", ({ mine, shown }) => {
            motion = TURNING_OVER;
            mark(drawnAt(BACKS), backsOf(LEFT));
            mark(drawnAt(OWN_HAND), { role: "own-hand" });
            const slot = laidAt(slotOf(LEFT), SLOT);

            seePlayed(laid(LEFT, SEVEN, { mine }));

            expect(slot.rear.playing[0]?.frames[0]).toEqual({ opacity: shown });
        });
    });

    describe("the lift", () => {
        it("lifts the card that took the trick and holds it lifted, and no other card", () => {
            const [taking, ...others] = finishedTrickDrawn();

            takingSeat = LEFT;
            flushSync();

            expect(taking?.card.playing).toEqual([expect.objectContaining({ stays: true })]);
            expect(playingOn(...others)).toEqual([]);
        });

        it("ends when the trick is gone", () => {
            const slots = finishedTrickDrawn();
            takingSeat = LEFT;
            flushSync();

            takingSeat = null;
            flushSync();

            expect(playingOn(...slots)).toEqual([]);
        });
    });

    describe("the gathering", () => {
        it("gathers every card of a trick whose pile top is marked after the glide began, once, and holds it", () => {
            const slots = finishedTrickDrawn();
            sweepingTo = LEFT;
            flushSync();
            const top = drawnAt(PILE);

            mark(top, TOP);
            flushSync();
            trick = finished();
            flushSync();

            for (const slot of slots) expect(slot.card.playing).toEqual([expect.objectContaining({ stays: true })]);
        });

        it("lets the pile's arriving top appear and stay as the trick becomes it", () => {
            finishedTrickDrawn();
            const top = drawnAt(PILE);
            mark(top, TOP);

            sweepingTo = LEFT;
            flushSync();

            expect(top.playing).toEqual([expect.objectContaining({ stays: true })]);
            expect(top.playing[0]?.frames.at(-1)).toEqual({ opacity: 1 });
        });

        it("ends on every card and on the pile's top when the stage has settled", () => {
            const slots = finishedTrickDrawn();
            const top = drawnAt(PILE);
            mark(top, TOP);
            sweepingTo = LEFT;
            flushSync();

            sweepingTo = null;
            flushSync();

            expect(playingOn(...slots, { top })).toEqual([]);
        });
    });

    it.each([
        {
            moment: "lifted",
            begin: () => {
                takingSeat = LEFT;
            },
        },
        {
            moment: "gathered",
            begin: () => {
                sweepingTo = LEFT;
            },
        },
    ])("keeps playing on a slot whose mark returns while its trick is $moment", ({ begin }) => {
        const [taking] = finishedTrickDrawn() as [ReturnType<typeof laidAt>];
        mark(drawnAt(PILE), TOP);
        begin();
        flushSync();
        const held = [...taking.card.playing];

        markAgain(taking.rests, slotOf(LEFT));

        expect(held).toHaveLength(1);
        expect(taking.card.playing).toEqual(held);
    });

    it("plays none of them while no set is on stage", () => {
        motion = undefined;
        for (const seat of [LEFT, RIGHT, NEAR]) mark(drawnAt(BACKS), backsOf(seat));
        const top = drawnAt(PILE);
        mark(top, TOP);
        const slots = slotsDrawn();

        seePlayed(...finished().cards);
        takingSeat = LEFT;
        flushSync();
        sweepingTo = LEFT;
        flushSync();

        expect(playingOn(...slots, { top })).toEqual([]);
    });
});
