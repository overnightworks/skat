import { describe, expect, it } from "vitest";
import { MOTION_SETS } from "#lib/motionSets.ts";
import {
    carryTimeline,
    flightTimeline,
    slideTimeline,
    turnOverTimeline,
    type Carry,
    type Flight,
    type HandSet,
    type Sides,
    type Slide,
    type TurnOver,
} from "#lib/takt/handling.ts";
import { drawnAt } from "#lib/takt/timeline.fixtures.ts";
import { sampled, type Place, type Pose, type Timeline, type Track } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";

const SEED = "table/1/8";
const SETS = Object.values(MOTION_SETS).map((set) => ({ id: set.id, hand: set.hand }));
const ARCHING = MOTION_SETS.verspielt.hand;
const FLAT = MOTION_SETS.dezent.hand;
const FRAME_SECONDS = 1 / 60;
const ACE: Card = { suit: "kreuz", rank: "ace" };
const SEVEN: Card = { suit: "karo", rank: "seven" };

const ON_THE_FELT: Place = { x: 195, y: 370, width: 46, turn: -7 };
const IN_THE_HAND: Place = { x: 120, y: 790, width: 74, turn: -9 };
const FURTHER_IN_THE_HAND: Place = { x: 300, y: 786, width: 74, turn: 8 };
const RESTING: Pose = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 };

const carried = (sides: Sides, about: Partial<Carry> = {}): Carry => ({
    from: ON_THE_FELT,
    to: IN_THE_HAND,
    sides,
    index: 0,
    ...about,
});
const SLIDE: Slide = { card: ACE, from: IN_THE_HAND, to: FURTHER_IN_THE_HAND };

// A place as near to `place` as a sum of pixels and degrees leaves it.
const nearly = ({ x, y, width, turn }: Place): Record<keyof Place, unknown> => ({
    x: expect.closeTo(x, 6),
    y: expect.closeTo(y, 6),
    width: expect.closeTo(width, 6),
    turn: expect.closeTo(turn, 6),
});

const framesOf = <Look>({ seconds, tracks }: Timeline<{ card: Track<Look> }>): Look[] =>
    sampled(tracks.card, seconds, FRAME_SECONDS);
const rearOf = (hand: HandSet, carry: Carry): number[] => {
    const { seconds, tracks } = carryTimeline(hand, SEED, carry);
    return sampled(tracks.rear, seconds, FRAME_SECONDS);
};

describe.each(SETS)("a card carried by hand in $id", ({ hand }) => {
    it.each<Sides>(["back", "back-from-edge", "turns-up"])(
        "starts where it lay and rests at its new place, showing its %s",
        (sides) => {
            const frames = framesOf(carryTimeline(hand, SEED, carried(sides)));
            const start = drawnAt(IN_THE_HAND, frames[0] as Pose);

            expect(start.x).toBeCloseTo(ON_THE_FELT.x, 6);
            expect(start.y).toBeCloseTo(ON_THE_FELT.y, 6);
            expect((frames[0] as Pose).turn).toBeCloseTo(ON_THE_FELT.turn - IN_THE_HAND.turn, 6);
            expect((frames[0] as Pose).tall).toBeCloseTo(ON_THE_FELT.width / IN_THE_HAND.width, 6);
            expect(frames.at(-1)).toEqual(RESTING);
        },
    );

    it("lasts as long as the set carries a card, and a later card of the moment leaves later", () => {
        const first = carryTimeline(hand, SEED, carried("back"));
        const second = carryTimeline(hand, SEED, carried("back", { index: 1 }));

        expect(first.seconds).toBe(hand.carrySeconds);
        expect(second.seconds).toBeGreaterThan(first.seconds);
        expect(second.tracks.card(second.seconds - hand.carrySeconds)).toEqual(second.tracks.card(0));
    });

    it("shows its back all the way where it is carried as a back", () => {
        expect(new Set(rearOf(hand, carried("back")))).toEqual(new Set([1]));
        expect(new Set(rearOf(hand, carried("back-from-edge")))).toEqual(new Set([1]));
    });

    it("leaves edge-on and has opened to its whole width when it rests", () => {
        const frames = framesOf(carryTimeline(hand, SEED, carried("back-from-edge")));
        const widths = frames.map(({ wide, tall }) => wide / tall);

        expect(widths[0]).toBeLessThan(0.1);
        expect(widths.at(-1)).toBe(1);
        expect(widths).toEqual([...widths].sort((narrow, wide) => narrow - wide));
    });

    it("is the same flight for the same game and card, another for the next card and for another game", () => {
        const flight = (seed: string, index: number): Pose[] =>
            framesOf(carryTimeline(hand, seed, carried("turns-up", { index })));

        expect(flight(SEED, 0)).toEqual(flight(SEED, 0));
        expect(flight(SEED, 1)).not.toEqual(flight(SEED, 0));
        expect(carryTimeline(ARCHING, "table/1/9", carried("back")).tracks.card(0.2)).not.toEqual(
            carryTimeline(ARCHING, SEED, carried("back")).tracks.card(0.2),
        );
    });
});

describe.each(SETS)("a flight between two places in $id", ({ hand }) => {
    const FLOWN: Flight = { from: ON_THE_FELT, to: IN_THE_HAND, sides: "back", label: "a card" };

    it("leaves at once and lasts as long as the set carries a card", () => {
        const { seconds, tracks } = flightTimeline(hand, SEED, FLOWN);

        expect(seconds).toBe(hand.carrySeconds);
        expect(tracks.card(FRAME_SECONDS)).not.toEqual(tracks.card(0));
        expect(tracks.card(seconds)).toEqual(RESTING);
    });

    it("is the same flight under the same label in the same game", () => {
        const midway = (): Pose => flightTimeline(hand, SEED, FLOWN).tracks.card(hand.carrySeconds / 2);

        expect(midway()).toEqual(midway());
    });

    it("lands where it is flown to though its element rests elsewhere, and flies the same way over the page", () => {
        const { seconds, tracks } = flightTimeline(hand, SEED, { ...FLOWN, rests: FURTHER_IN_THE_HAND });
        const drawn = (since: number): Place => drawnAt(FURTHER_IN_THE_HAND, tracks.card(since));
        const atItsRest = drawnAt(IN_THE_HAND, flightTimeline(hand, SEED, FLOWN).tracks.card(seconds / 2));

        expect(drawn(0)).toEqual(nearly(ON_THE_FELT));
        expect(drawn(seconds / 2)).toEqual(nearly(atItsRest));
        expect(drawn(seconds)).toEqual(nearly(IN_THE_HAND));
    });
});

describe("a flight in a set that carries a card in a bow", () => {
    const midway = (label: string, seed = SEED): Pose =>
        flightTimeline(ARCHING, seed, { from: ON_THE_FELT, to: IN_THE_HAND, sides: "back", label }).tracks.card(
            ARCHING.carrySeconds / 2,
        );

    it("is another under another label and in another game", () => {
        expect(midway("another card")).not.toEqual(midway("a card"));
        expect(midway("a card", "table/1/9")).not.toEqual(midway("a card"));
    });
});

describe("a card carried in a set that turns it over", () => {
    it("shows its back first and its face last, and stands edge-on between them", () => {
        const rear = rearOf(ARCHING, carried("turns-up"));
        const widths = framesOf(carryTimeline(ARCHING, SEED, carried("turns-up"))).map(({ wide, tall }) => wide / tall);

        expect(rear[0]).toBe(1);
        expect(rear.at(-1)).toBe(0);
        expect(rear).toEqual([...rear].sort((one, other) => other - one));
        expect(Math.min(...widths)).toBeLessThan(0.2);
    });

    it("rises and comes down again where it lies when it is carried nowhere", () => {
        const frames = framesOf(carryTimeline(ARCHING, SEED, carried("back", { from: IN_THE_HAND })));

        expect(frames.every(({ x, y }) => Number.isFinite(x) && Number.isFinite(y))).toBe(true);
        expect(frames.at(-1)).toEqual(RESTING);
    });

    it("rises above the straight way between its places", () => {
        const { tracks, seconds } = carryTimeline(ARCHING, SEED, carried("back", { from: FURTHER_IN_THE_HAND }));
        const halfway = drawnAt(IN_THE_HAND, tracks.card(seconds / 2));

        expect(halfway.y).toBeLessThan(Math.min(IN_THE_HAND.y, FURTHER_IN_THE_HAND.y));
    });
});

describe("a lying card that turns over", () => {
    const LYING: TurnOver = { at: IN_THE_HAND, rests: FURTHER_IN_THE_HAND };
    const turning = turnOverTimeline(ARCHING, LYING);

    it("shows its back first and its face last, and stands edge-on between them", () => {
        const rear = sampled(turning.tracks.rear, turning.seconds, FRAME_SECONDS);
        const widths = framesOf(turning).map(({ wide, tall }) => wide / tall);

        expect(rear[0]).toBe(1);
        expect(rear.at(-1)).toBe(0);
        expect(rear).toEqual([...rear].sort((one, other) => other - one));
        expect(Math.min(...widths)).toBeLessThan(0.2);
    });

    it("lies where it lay before and after, though its element rests elsewhere", () => {
        const lies = (since: number): Place => drawnAt(FURTHER_IN_THE_HAND, turning.tracks.card(since));

        expect(lies(0)).toEqual(nearly(IN_THE_HAND));
        expect(lies(turning.seconds)).toEqual(nearly(IN_THE_HAND));
    });

    it("turns over in less time than the set carries a card", () => {
        expect(turning.seconds).toBeLessThan(ARCHING.carrySeconds);
    });
});

describe("a card carried in a set that turns none over", () => {
    it("shows its face all the way and appears as it leaves", () => {
        const frames = framesOf(carryTimeline(FLAT, SEED, carried("turns-up")));

        expect(new Set(rearOf(FLAT, carried("turns-up")))).toEqual(new Set([0]));
        expect(frames[0]?.opacity).toBe(0);
        expect(frames.at(-1)?.opacity).toBe(1);
    });

    it("keeps to the straight way between its places", () => {
        const level: Carry = carried("back", { from: FURTHER_IN_THE_HAND, to: { ...IN_THE_HAND, turn: 0 } });
        const { tracks, seconds } = carryTimeline(FLAT, SEED, level);
        const along = (FURTHER_IN_THE_HAND.y - IN_THE_HAND.y) / (FURTHER_IN_THE_HAND.x - IN_THE_HAND.x);
        const halfway = tracks.card(seconds / 2);

        expect(halfway.y).toBeCloseTo(halfway.x * along, 6);
    });
});

describe.each(SETS)("a held card that slides in $id", ({ hand }) => {
    it("starts where it stood and rests at its new place, whole all the way", () => {
        const frames = framesOf(slideTimeline(hand, SEED, SLIDE));
        const start = drawnAt(FURTHER_IN_THE_HAND, frames[0] as Pose);

        expect(start.x).toBeCloseTo(IN_THE_HAND.x, 6);
        expect(start.y).toBeCloseTo(IN_THE_HAND.y, 6);
        expect((frames[0] as Pose).turn).toBeCloseTo(IN_THE_HAND.turn - FURTHER_IN_THE_HAND.turn, 6);
        expect(frames.at(-1)).toEqual(RESTING);
        expect(new Set(frames.map(({ wide, tall, opacity }) => [wide, tall, opacity].join()))).toEqual(
            new Set(["1,1,1"]),
        );
    });

    it("lasts no longer than the set's slide and its longest wait, and each card waits its own time", () => {
        const [ace, seven] = [slideTimeline(hand, SEED, SLIDE), slideTimeline(hand, SEED, { ...SLIDE, card: SEVEN })];

        expect(ace.seconds).toBeGreaterThanOrEqual(hand.slideSeconds);
        expect(ace.seconds).toBeLessThanOrEqual(hand.slideSeconds + hand.staggerSeconds);
        expect(seven.seconds).not.toBe(ace.seconds);
        expect(slideTimeline(hand, SEED, SLIDE).seconds).toBe(ace.seconds);
    });
});

describe("a held card that slides far", () => {
    it("hops over its neighbours in a set with an arc and slides flat in one without", () => {
        const level: Slide = {
            card: ACE,
            from: { ...IN_THE_HAND, turn: 0 },
            to: { ...FURTHER_IN_THE_HAND, y: IN_THE_HAND.y, turn: 0 },
        };
        const halfway = (hand: HandSet): Pose => {
            const { tracks, seconds } = slideTimeline(hand, SEED, level);
            return tracks.card(seconds - hand.slideSeconds / 2);
        };

        expect(halfway(ARCHING).y).toBeLessThan(0);
        expect(halfway(FLAT).y).toBeCloseTo(0, 6);
    });
});
