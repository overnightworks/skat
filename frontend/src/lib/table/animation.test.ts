import { describe, expect, it } from "vitest";
import { MOTION_SETS } from "#lib/motionSets.ts";
import { KNOCK_GAP_SECONDS } from "#lib/reactionSounds.ts";
import { fork } from "#lib/takt/seed.ts";
import { RINGING_MILLISECONDS } from "#lib/bell.svelte.ts";
import {
    joltsOf,
    lieOf,
    movedOf,
    pathData,
    timelineOf,
    type AnimationSpec,
    type Beat,
    type ChairMomentSpec,
    type Measured,
} from "./animation.ts";

const TOSS: Beat = {
    law: "toss",
    slide: 0.2,
    lift: 1,
    swell: 0.2,
    ease: 0.5,
    squash: 0.05,
    startSize: 0.5,
    spin: { least: 120, most: 200 },
    carry: { least: 4, most: 9 },
};
const LANDS: Beat = { law: "jolt", on: "table", strikes: 1, reach: 0.01, sway: 0.4 };
const spec = (beats: Beat[]): AnimationSpec => ({ pace: "throw", from: "thrower", to: "felt", shapes: [], beats });
const COASTER = spec([TOSS, LANDS, { law: "rest", turn: { least: -25, most: 25 } }, { law: "fade", from: 0.8 }]);
const KNOCK = spec([
    { law: "jolt", on: "thrower", strikes: 2, reach: 0.1, sway: 0.3 },
    { law: "jolt", on: "table", strikes: 2, reach: 0.01, sway: 0.4 },
]);
const MEASURED: Measured = {
    start: { x: 40, y: 60 },
    landing: { x: 200, y: 300, width: 66 },
    heights: { thrower: 50, table: 400 },
};
const draws = () => fork("table/1/1", "reaction/7/toss");
const SETS = Object.values(MOTION_SETS).map((set) => ({ set }));

describe.each(SETS)("a spec compiled in a motion set", ({ set }) => {
    const { emoteLandsSeconds: flight, emoteRestsSeconds: rest } = set;

    it("lasts the set's flight and its rest", () => {
        expect(timelineOf(COASTER, MEASURED, set, draws()).timeline.seconds).toBeCloseTo(flight + rest);
    });

    it("starts its toss at the start's place and touches the landing as the flight ends", () => {
        const { tracks } = timelineOf(COASTER, MEASURED, set, draws()).timeline;
        const [leaves, touches, lies] = [tracks(0), tracks(flight), tracks(flight + TOSS.slide * rest)];

        expect([leaves.x, leaves.y]).toEqual([40 - 200, 60 - 300]);
        expect(leaves.wide).toBeCloseTo(TOSS.startSize);
        expect(Math.abs(leaves.turn)).toBeGreaterThanOrEqual(TOSS.spin.least);
        expect(Math.hypot(touches.x, touches.y)).toBeLessThan(Math.hypot(leaves.x, leaves.y) / 2);
        expect(Math.hypot(lies.x, lies.y)).toBeCloseTo(0);
        expect(lies.turn).toBeCloseTo(0);
    });

    it("strikes a knock at the impact and again at the knock's gap", () => {
        const [chair] = timelineOf(KNOCK, MEASURED, set, draws()).jolts;
        const reach = 0.1 * 50;
        const struckBy = (from: number): number =>
            Math.max(...Array.from({ length: 60 }, (_, step) => chair?.track(from + step / 1000).y ?? 0));

        expect(chair?.track(flight).y).toBe(0);
        expect(struckBy(flight)).toBeCloseTo(reach, 1);
        expect(struckBy(flight + KNOCK_GAP_SECONDS)).toBeCloseTo(reach, 1);
    });

    it("starts a jolt at its first strike and ends it as its last has rung out", () => {
        const jolts = timelineOf(KNOCK, MEASURED, set, draws()).jolts;
        const [landing] = timelineOf(COASTER, MEASURED, set, draws()).jolts;

        expect(jolts.map(({ on, startsAfter }) => ({ on, startsAfter }))).toEqual([
            { on: "thrower", startsAfter: flight },
            { on: "table", startsAfter: flight },
        ]);
        for (const { seconds, track } of jolts) {
            expect(seconds - flight).toBeCloseTo((landing?.seconds ?? 0) - flight + KNOCK_GAP_SECONDS);
            expect(track(seconds).y).toBeCloseTo(0, 1);
            expect(track(seconds + 1)).toMatchObject({ x: 0, y: 0 });
        }
    });

    it("fades once, from its share of the rest until the rest ends", () => {
        const { seconds, tracks } = timelineOf(COASTER, MEASURED, set, draws()).timeline;

        expect(tracks(flight + 0.8 * rest).opacity).toBe(1);
        expect(tracks(flight + 0.9 * rest).opacity).toBeCloseTo(0.5);
        expect(tracks(seconds).opacity).toBeCloseTo(0);
    });

    it("stays shown to its end when it holds no fade", () => {
        const { seconds, tracks } = timelineOf(spec([TOSS, LANDS]), MEASURED, set, draws()).timeline;

        expect(tracks(seconds).opacity).toBe(1);
    });

    it("lets a throw whose start is not marked lie at its landing with no flight", () => {
        const { timeline, jolts } = timelineOf(COASTER, { ...MEASURED, start: undefined }, set, draws());

        expect(timeline.tracks(0)).toEqual({ x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 });
        expect(timeline.seconds).toBeCloseTo(flight + rest);
        expect(jolts).toHaveLength(1);
    });

    it("shakes no place the page has not marked", () => {
        expect(
            timelineOf(KNOCK, { ...MEASURED, heights: { table: 400 } }, set, draws()).jolts.map(({ on }) => on),
        ).toEqual(["table"]);
    });

    it("draws the same flight for the same throw on every page", () => {
        const [one, other] = [timelineOf(COASTER, MEASURED, set, draws()), timelineOf(COASTER, MEASURED, set, draws())];

        expect(one.timeline.tracks(flight / 2)).toEqual(other.timeline.tracks(flight / 2));
    });
});

const SLAM: ChairMomentSpec = {
    pace: "stamp",
    beats: [
        { law: "slam", on: "stamp", fromSize: 2.4, fromTurn: -14, give: 0.12 },
        { law: "jolt", on: "table", strikes: 1, reach: 0.01, sway: 0.4 },
    ],
};
const SWING: ChairMomentSpec = {
    pace: "bell",
    beats: [
        { law: "swing", on: "cowbell", fromTurn: -30, drop: 0.5 },
        { law: "jolt", on: "seat", strikes: 1, reach: 0.1, sway: 0.3 },
    ],
};
const HOP: ChairMomentSpec = {
    pace: "tap",
    beats: [{ law: "jolt", on: "coasters", strikes: 1, reach: -0.3, sway: 0 }],
};
const HEIGHTS = { table: 400, seat: 50, cowbell: 80, coasters: 30 };

describe.each(SETS)("a chair moment compiled in a motion set", ({ set }) => {
    it("slams its part down over the set's fall, hits at the impact and lets it settle after", () => {
        const { seconds, tracks } = movedOf(SLAM, HEIGHTS, set);
        const stamp = tracks.stamp;

        expect(stamp?.(0)).toMatchObject({ wide: 2.4, turn: -14, opacity: 0 });
        expect(stamp?.(set.stampLandsSeconds).wide).toBeCloseTo(1 - 0.12);
        expect(seconds).toBeGreaterThan(set.stampLandsSeconds);
        expect(stamp?.(seconds)).toEqual({ x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 });
    });

    it("swings its part in by its share of the part's height and rings it out until the ring's end", () => {
        const { seconds, tracks } = movedOf(SWING, HEIGHTS, set);
        const cowbell = tracks.cowbell;

        expect(cowbell?.(0)).toMatchObject({ y: -0.5 * 80, turn: -30 });
        expect(cowbell?.(set.bellRingsSeconds).y).toBeCloseTo(0);
        expect(cowbell?.(set.bellRingsSeconds).turn).toBeGreaterThan(0);
        expect(seconds).toBeCloseTo(RINGING_MILLISECONDS / 1000);
        expect(cowbell?.(seconds).turn).toBe(0);
    });

    it.each([
        { name: "the table as the stamp hits", spec: SLAM, on: "table", impact: set.stampLandsSeconds, reach: 4 },
        { name: "the chair as the cowbell rings", spec: SWING, on: "seat", impact: set.bellRingsSeconds, reach: 5 },
        {
            name: "a coaster upwards as the tap moves it",
            spec: HOP,
            on: "coasters",
            impact: set.objectMovesSeconds,
            reach: -9,
        },
    ])("strikes $name", ({ spec, on, impact, reach }) => {
        const [jolt] = joltsOf(spec, HEIGHTS, set);
        const driven = Array.from({ length: 60 }, (_, step) => jolt?.track(impact + step / 1000).y ?? 0);
        const furthest = reach < 0 ? Math.min(...driven) : Math.max(...driven);

        expect(jolt?.on).toBe(on);
        expect(jolt?.startsAfter).toBe(impact);
        expect(jolt?.track(impact).y).toBeCloseTo(0);
        expect(furthest).toBeCloseTo(reach, 1);
    });

    it("moves no part whose height the page has not measured, and still slams one it needs no measure of", () => {
        expect(movedOf(SWING, {}, set)).toEqual({ seconds: 0, tracks: {} });
        expect(movedOf(SLAM, {}, set).tracks.stamp).toBeDefined();
    });
});

describe("a spec with no set in force", () => {
    it("moves no marked part and shakes no place", () => {
        expect(movedOf(SLAM, HEIGHTS, undefined)).toEqual({ seconds: 0, tracks: {} });
        expect(joltsOf(SLAM, HEIGHTS, undefined)).toEqual([]);
    });

    it("lies at once and shakes nothing", () => {
        const { timeline, jolts } = timelineOf(COASTER, MEASURED, undefined, draws());

        expect(timeline.seconds).toBe(0);
        expect(timeline.tracks(0)).toEqual({ x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 });
        expect(jolts).toEqual([]);
    });
});

describe("the lie of a spec", () => {
    it("is a turn within its rest, the same for the same throw", () => {
        const lie = lieOf(COASTER, draws());

        expect(lie).toBe(lieOf(COASTER, draws()));
        expect(Math.abs(lie ?? Number.NaN)).toBeLessThanOrEqual(25);
    });

    it("is none for a spec whose shapes lie nowhere", () => {
        expect(lieOf(KNOCK, draws())).toBeNull();
    });
});

describe("a path's commands", () => {
    it("join into its d", () => {
        expect(
            pathData([
                { command: "M", x: 1, y: 2 },
                { command: "L", x: 3, y: 4.5 },
                { command: "C", x1: 1, y1: 2, x2: 3, y2: 4, x: 5, y: 6 },
                { command: "Q", x1: 7, y1: 8, x: 9, y: 10 },
                { command: "A", rx: 5, ry: 6, turn: 0, large: false, sweep: true, x: 11, y: -12 },
                { command: "Z" },
            ]),
        ).toBe("M1 2L3 4.5C1 2 3 4 5 6Q7 8 9 10A5 6 0 0 1 11 -12Z");
    });
});
