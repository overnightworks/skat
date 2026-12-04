import { describe, expect, it } from "vitest";
import { joltTimeline, slamTimeline, swingTimeline } from "#lib/takt/jolt.ts";
import { sampled } from "#lib/takt/timeline.ts";

const FRAME_SECONDS = 1 / 240;
const KNOCK = { strikes: 2, gapSeconds: 0.13, down: 6, across: 2 };
const REST = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 };

const looksOf = (jolt: typeof KNOCK) => {
    const { seconds, tracks } = joltTimeline(jolt);
    return sampled(tracks, seconds, FRAME_SECONDS);
};

describe("a jolt", () => {
    it("starts and ends where its place rests", () => {
        const { seconds, tracks } = joltTimeline(KNOCK);

        expect(tracks(0)).toEqual(REST);
        expect(tracks(seconds).y).toBeCloseTo(0, 1);
        expect(tracks(seconds).x).toBeCloseTo(0, 1);
        expect(tracks(seconds + 1)).toEqual(REST);
    });

    it.each([
        { name: "one strike", jolt: { ...KNOCK, strikes: 1 } },
        { name: "two strikes that fall before the first has rung out", jolt: KNOCK },
        { name: "a strike upwards", jolt: { ...KNOCK, down: -6 } },
    ])("stays within its reach down and across: $name", ({ jolt }) => {
        const looks = looksOf(jolt);

        expect(Math.max(...looks.map(({ y }) => Math.abs(y)))).toBeCloseTo(Math.abs(jolt.down), 1);
        expect(Math.max(...looks.map(({ x }) => Math.abs(x)))).toBeCloseTo(jolt.across, 1);
        for (const { x, y } of looks) {
            expect(Math.abs(y)).toBeLessThanOrEqual(Math.abs(jolt.down));
            expect(Math.abs(x)).toBeLessThanOrEqual(jolt.across);
        }
    });

    it("moves nothing but the place's way: no turn, no size, no fading", () => {
        for (const { turn, wide, tall, opacity } of looksOf(KNOCK))
            expect({ turn, wide, tall, opacity }).toEqual({ turn: 0, wide: 1, tall: 1, opacity: 1 });
    });

    it("drives its place to its reach again when its second strike falls at the gap", () => {
        const { tracks } = joltTimeline(KNOCK);
        const justBefore = tracks(KNOCK.gapSeconds - FRAME_SECONDS).y;
        const struckAgain = Math.max(
            ...[1, 2, 3, 4, 5, 6, 7, 8].map((frame) => tracks(KNOCK.gapSeconds + frame * FRAME_SECONDS).y),
        );

        expect(Math.abs(justBefore)).toBeLessThan(KNOCK.down / 2);
        expect(struckAgain).toBeCloseTo(KNOCK.down, 1);
    });

    it("lasts one gap longer for each further strike", () => {
        const one = joltTimeline({ ...KNOCK, strikes: 1 }).seconds;

        expect(joltTimeline(KNOCK).seconds).toBeCloseTo(one + KNOCK.gapSeconds);
    });
});

const STAMPED = { fallSeconds: 0.3, fromSize: 2.4, fromTurn: -14, give: 0.12 };

describe("a slam", () => {
    it("waits unseen at the size and the turn it comes down from", () => {
        const { tracks } = slamTimeline(STAMPED);

        expect(tracks(0)).toEqual({ ...REST, wide: 2.4, tall: 2.4, turn: -14, opacity: 0 });
        expect(tracks(-1)).toEqual(tracks(0));
    });

    it("hits its place as its fall ends, seen whole, and gives way by its give", () => {
        const { tracks } = slamTimeline(STAMPED);
        const hit = tracks(STAMPED.fallSeconds);

        expect(hit.turn).toBeCloseTo(0);
        expect(hit.opacity).toBe(1);
        expect(hit.wide).toBeCloseTo(1 - STAMPED.give);
        expect(hit.tall).toBe(hit.wide);
    });

    it("comes down ever smaller until it hits and is seen from the middle of its fall on", () => {
        const { tracks } = slamTimeline(STAMPED);
        const falling = sampled(tracks, STAMPED.fallSeconds, FRAME_SECONDS).slice(0, -1);

        expect(falling.map(({ wide }) => wide)).toEqual([...falling.map(({ wide }) => wide)].sort((a, b) => b - a));
        expect(Math.min(...falling.map(({ wide }) => wide))).toBeGreaterThan(1);
        expect(tracks(STAMPED.fallSeconds / 2).opacity).toBe(1);
    });

    it("ends at rest on its place once its give has faded, and never moves off it", () => {
        const { seconds, tracks } = slamTimeline(STAMPED);

        expect(seconds).toBeGreaterThan(STAMPED.fallSeconds);
        expect(tracks(seconds - FRAME_SECONDS).wide).toBeCloseTo(1, 2);
        expect(tracks(seconds)).toEqual(REST);
        expect(tracks(seconds + 1)).toEqual(REST);
        for (const { x, y } of sampled(tracks, seconds, FRAME_SECONDS)) expect({ x, y }).toEqual({ x: 0, y: 0 });
    });

    it("ends with its fall when it does not give way", () => {
        const { seconds, tracks } = slamTimeline({ ...STAMPED, give: 0 });

        expect(seconds).toBe(STAMPED.fallSeconds);
        expect(tracks(seconds)).toEqual(REST);
    });
});

const RUNG = { swingSeconds: 0.3, ringingSeconds: 2.7, fromTurn: -30, fromAbove: 40 };

describe("a swing", () => {
    it("starts above its place, turned to the side it swings in from", () => {
        expect(swingTimeline(RUNG).tracks(0)).toEqual({ ...REST, y: -40, turn: -30 });
    });

    it("has fallen in and reached the other side as its swing ends", () => {
        const { tracks } = swingTimeline(RUNG);
        const rings = tracks(RUNG.swingSeconds);

        expect(rings.y).toBeCloseTo(0);
        expect(rings.turn).toBeGreaterThan(0);
        expect(rings.turn).toBeLessThan(-RUNG.fromTurn);
    });

    it("swings in from the other side when its turn is the other way", () => {
        const { tracks } = swingTimeline({ ...RUNG, fromTurn: 30 });

        expect(tracks(0).turn).toBe(30);
        expect(tracks(RUNG.swingSeconds).turn).toBeLessThan(0);
    });

    it("rings out in turns that each reach less far than the one before", () => {
        const { seconds, tracks } = swingTimeline(RUNG);
        const turns = sampled(tracks, seconds, FRAME_SECONDS).map(({ turn }) => turn);
        const reached = turns.filter(
            (turn, frame) =>
                frame > 0 &&
                frame < turns.length - 1 &&
                Math.abs(turn) > Math.abs(turns[frame - 1] as number) &&
                Math.abs(turn) >= Math.abs(turns[frame + 1] as number),
        );

        expect(reached.length).toBeGreaterThan(3);
        expect(reached.map(Math.abs)).toEqual([...reached.map(Math.abs)].sort((a, b) => b - a));
        expect(Math.sign(reached[0] as number)).toBe(-Math.sign(reached[1] as number));
    });

    it("hangs still within its ringing and ends as it hangs", () => {
        const { seconds, tracks } = swingTimeline(RUNG);
        const late = sampled((at) => tracks(seconds * 0.75 + at), seconds * 0.25, FRAME_SECONDS);

        expect(seconds).toBeCloseTo(RUNG.swingSeconds + RUNG.ringingSeconds);
        for (const { turn } of late) expect(Math.abs(turn)).toBeLessThan(0.5);
        expect(tracks(seconds)).toEqual(REST);
        expect(tracks(seconds + 1)).toEqual(REST);
    });

    it("moves nothing but its fall and its turn: no way across, no size, no fading", () => {
        const { seconds, tracks } = swingTimeline(RUNG);

        for (const { x, wide, tall, opacity } of sampled(tracks, seconds, FRAME_SECONDS))
            expect({ x, wide, tall, opacity }).toEqual({ x: 0, wide: 1, tall: 1, opacity: 1 });
    });

    it("has swung in by the end of a swing nothing rings out after", () => {
        const { seconds, tracks } = swingTimeline({ ...RUNG, ringingSeconds: 0 });

        expect(seconds).toBe(RUNG.swingSeconds);
        expect(tracks(seconds)).toEqual(REST);
    });
});
