// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, describe, expect, it } from "vitest";
import { MOTION_SETS, type MotionSet } from "#lib/motionSets.ts";
import { seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import type { Thrown } from "../../routes/(start)/reaction.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { drawnAt, mark, startsOff, takeAllAway, type Drawn } from "./anchors.fixtures.ts";
import type { AnimationSpec, Beat } from "./animation.ts";
import { reactionMoments, type ReactionReadings, type ReactionTalk } from "./reactionMoments.svelte.ts";

const LANDS: Beat = { law: "jolt", on: "table", strikes: 1, reach: 0.01, sway: 0.4 };
const FLIES: AnimationSpec = {
    pace: "throw",
    from: "thrower",
    to: "felt",
    shapes: [],
    beats: [
        {
            law: "toss",
            slide: 0.2,
            lift: 1,
            swell: 0.2,
            ease: 0.5,
            squash: 0.05,
            startSize: 0.5,
            spin: { least: 120, most: 200 },
            carry: { least: 4, most: 9 },
        },
        LANDS,
        { law: "rest", turn: { least: -25, most: 25 } },
        { law: "fade", from: 0.8 },
    ],
};
const KNOCKS: AnimationSpec = {
    ...FLIES,
    beats: [
        { law: "jolt", on: "thrower", strikes: 2, reach: 0.1, sway: 0.3 },
        { law: "jolt", on: "table", strikes: 2, reach: 0.01, sway: 0.4 },
    ],
};
const SPECS = { clap: FLIES, laugh: FLIES, gasp: FLIES, fire: FLIES, cheers: FLIES, knock: KNOCKS };
const MOVING = MOTION_SETS.verspielt;
const SEAT = 1;
const fire = (number: number, seat: number | null = SEAT): Thrown => ({
    number,
    reaction: "fire",
    by_seat: seat,
    by_name: seat === null ? null : "Anna",
});
const knock = (number: number, seat: number | null = SEAT): Thrown => ({ ...fire(number, seat), reaction: "knock" });

// A page as a look marks it: the table, the felt and the thrower's chair, showing a table between two games unless the
// test shows another or none. A throw's drawing is marked as it is listed, as the layer does, unless the test draws
// later.
interface Stage {
    readonly talk: ReactionTalk;
    readonly table: Drawn;
    readonly chair: Drawn;
    readonly drawings: Map<number, Drawn>;
    readonly throwing: (...flying: Thrown[]) => void;
    readonly moving: (set: MotionSet | undefined) => void;
    readonly draw: () => void;
}

let stop: (() => void) | undefined;

function stage({
    flying = [],
    shown = tableBetweenGames(SEAT, seriesAt()),
    moves = true,
}: { flying?: Thrown[]; shown?: Table | null; moves?: boolean } = {}): Stage {
    const state = $state<{ flying: Thrown[]; set: MotionSet | undefined }>({ flying, set: moves ? MOVING : undefined });
    const table = drawnAt({ x: 200, y: 400, width: 400, turn: 0 });
    const chair = drawnAt({ x: 60, y: 120, width: 50, turn: 0 });
    mark(table, { role: "table" });
    mark(drawnAt({ x: 200, y: 400, width: 360, turn: 0 }), { role: "felt" });
    mark(chair, { role: "chair", seat: SEAT });
    const drawings = new Map<number, Drawn>();
    let talk: ReactionTalk | undefined;
    const readings: ReactionReadings = {
        flying: () => state.flying,
        specs: SPECS,
        table: () => shown,
        motion: () => state.set,
    };
    const draw = (): void => {
        for (const { number, x, y } of talk?.thrown ?? []) {
            if (drawings.has(number)) continue;
            const drawing = drawnAt({ x: 20 + x * 360, y: 220 + y * 360, width: 66, turn: 0 });
            drawings.set(number, drawing);
            mark(drawing, { role: "thrown", number });
        }
        flushSync();
    };
    stop = $effect.root(() => {
        talk = reactionMoments(readings);
    });
    flushSync();
    return {
        talk: talk as ReactionTalk,
        table,
        chair,
        drawings,
        throwing: (...thrown) => {
            state.flying = thrown;
            flushSync();
        },
        moving: (moves) => {
            state.set = moves;
            flushSync();
        },
        draw,
    };
}

afterEach(() => {
    stop?.();
    takeAllAway();
});

describe("a throw this page saw arrive", () => {
    it("is listed with its number, its emote and its word", () => {
        const { talk, throwing } = stage();

        throwing(fire(7));

        expect(talk.thrown).toMatchObject([{ number: 7, emote: "fire" }]);
        expect(talk.thrown[0]?.word).not.toBe("");
    });

    it("flies once its drawing is marked, lands with one shake of the table, and is not played again", () => {
        const { throwing, draw, drawings, table } = stage();

        throwing(fire(7));
        expect(table.playing).toEqual([]);
        draw();
        throwing(fire(7), fire(8));

        expect(drawings.get(7)?.playing).toHaveLength(1);
        expect(drawings.get(7)?.playing[0]).toMatchObject({ stays: true, adds: false });
        expect(table.playing).toMatchObject([{ adds: true }]);
    });

    it("leaves the list as it is no longer among the flying ones", () => {
        const { talk, throwing, draw } = stage();
        throwing(fire(7), fire(8));
        draw();

        throwing(fire(8));

        expect(talk.thrown.map(({ number }) => number)).toEqual([8]);
    });

    it("shakes the table once for each of six landings at once, none replacing another", () => {
        const { throwing, draw, table } = stage();

        throwing(...[1, 2, 3, 4, 5, 6].map((number) => fire(number)));
        draw();

        expect(table.playing).toHaveLength(6);
        expect(table.playing.every(({ adds }) => adds)).toBe(true);
    });
});

describe("a throw already flying when the moment starts", () => {
    it("is not listed, told or played", () => {
        const { talk, draw, table } = stage({ flying: [fire(3)] });

        draw();

        expect(talk.thrown).toEqual([]);
        expect(talk.sentence).toBeNull();
        expect(table.playing).toEqual([]);
    });
});

describe("a throw that arrives on a page that shows no table", () => {
    it("is not listed, told or played", () => {
        const { talk, throwing, draw, table } = stage({ shown: null });

        throwing(fire(3));
        draw();

        expect(talk.thrown).toEqual([]);
        expect(talk.sentence).toBeNull();
        expect(table.playing).toEqual([]);
    });
});

describe("a knock", () => {
    it("lies nowhere and shakes its thrower's chair and the table, each as a play that adds", () => {
        const { talk, throwing, table, chair } = stage();

        throwing(knock(4));

        expect(talk.thrown).toEqual([]);
        expect(chair.playing).toMatchObject([{ adds: true }]);
        expect(table.playing).toMatchObject([{ adds: true }]);
    });
});

describe("a throw of a reaction this page has no spec for", () => {
    it("is neither listed nor played", () => {
        const { talk, throwing, table } = stage();

        throwing({ ...fire(9), reaction: "unheard" });

        expect(talk.thrown).toEqual([]);
        expect(table.playing).toEqual([]);
    });
});

describe("a watcher's throw", () => {
    it("flies from the felt's near edge and shakes no chair", () => {
        const { throwing, draw, drawings, chair } = stage();

        throwing(fire(5, null));
        draw();

        const lies = drawings.get(5)?.getBoundingClientRect();
        const [across, down] = startsOff(drawings.get(5) as Drawn);
        expect((lies?.left ?? 0) + 33 + (across ?? 0)).toBeCloseTo(200, 0);
        expect((lies?.top ?? 0) + 33 + (down ?? 0)).toBeCloseTo(580, 0);
        expect(chair.playing).toEqual([]);
    });

    it("knocks the table alone, having no chair to shake", () => {
        const { throwing, table, chair } = stage();

        throwing(knock(6, null));

        expect(table.playing).toMatchObject([{ adds: true }]);
        expect(chair.playing).toEqual([]);
    });
});

describe("where a throw lands", () => {
    it("differs for throws that follow each other", () => {
        const { talk, throwing } = stage();

        throwing(...[1, 2, 3, 4, 5, 6].map((number) => fire(number)));

        const slots = talk.thrown.map(({ x, y }) => `${x.toFixed(1)}/${y.toFixed(1)}`);
        expect(new Set(slots).size).toBe(6);
    });

    it("is the same on two pages with the same seed and number, whatever else lies there", () => {
        const one = stage();
        one.throwing(fire(9));
        const lies = one.talk.thrown[0];
        stop?.();

        const other = stage();
        other.throwing(fire(2), fire(9), fire(11));

        expect(other.talk.thrown[1]).toEqual(lies);
    });

    it("differs between games", () => {
        const one = stage();
        one.throwing(fire(9));
        const lies = one.talk.thrown[0];
        stop?.();

        const next = seriesAt({ game_number: seriesAt().game_number + 1 });
        const other = stage({ shown: tableBetweenGames(SEAT, next) });
        other.throwing(fire(9));

        expect(other.talk.thrown[0]).not.toEqual(lies);
    });
});

describe("a throw seen while the stage does not move", () => {
    it("lies with no flight and no shake, and flies no later when the stage moves again", () => {
        const { talk, throwing, draw, moving, drawings, table } = stage({ moves: false });

        throwing(fire(7));
        draw();
        moving(MOVING);

        expect(talk.thrown).toHaveLength(1);
        expect(drawings.get(7)?.playing).toEqual([]);
        expect(table.playing).toEqual([]);
    });

    it("rests where it lies when the stage stops moving while it flies", () => {
        const { throwing, draw, moving, drawings, table } = stage();
        throwing(fire(7));
        draw();

        moving(undefined);

        expect(drawings.get(7)?.playing).toEqual([]);
        expect(table.playing).toEqual([]);
    });
});

describe("the sentence", () => {
    it("names who threw the latest listed throw and what, and is gone once it left", () => {
        const { talk, throwing } = stage();

        throwing(fire(7), fire(8, null));
        const watchers = talk.sentence;
        throwing(fire(7));
        const named = talk.sentence;
        throwing();

        expect(named).toMatch(/^Anna /);
        expect(named).toBe(`Anna ${String(watchers)}`);
        expect(talk.sentence).toBeNull();
    });
});
