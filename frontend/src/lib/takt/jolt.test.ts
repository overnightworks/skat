import { describe, expect, it } from "vitest";
import { joltTimeline } from "#lib/takt/jolt.ts";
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
