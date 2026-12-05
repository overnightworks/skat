// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";
import { EVERY_HAND_DEALT, FOREHAND, kontraWith, MIDDLEHAND, REARHAND, table } from "#lib/cues.fixtures.ts";
import { MOTION_SETS, type MotionSet } from "#lib/motionSets.ts";
import type { Table, Word } from "../../routes/(start)/tables.ts";
import { drawnAt, mark, playOut, takeAllAway, type Drawn, type Played } from "./anchors.fixtures.ts";
import type { ChairMomentSpecs } from "./animation.ts";
import { chairMoments } from "./chairMoments.svelte.ts";

const SPECS: ChairMomentSpecs = {
    slam: {
        pace: "stamp",
        beats: [
            { law: "slam", on: "stamp", fromSize: 2.4, fromTurn: -14, give: 0.1 },
            { law: "jolt", on: "table", strikes: 1, reach: 0.01, sway: 0.4 },
        ],
    },
    swing: {
        pace: "bell",
        beats: [
            { law: "swing", on: "cowbell", fromTurn: -30, drop: 0.5 },
            { law: "jolt", on: "seat", strikes: 1, reach: 0.1, sway: 0.3 },
        ],
    },
    hop: { pace: "tap", beats: [{ law: "jolt", on: "coasters", strikes: 1, reach: -0.3, sway: 0 }] },
};
const MOVING = MOTION_SETS.verspielt;
const SEATS = [FOREHAND, MIDDLEHAND, REARHAND];
const COASTER_HEIGHTS: Record<number, number> = { [FOREHAND]: 30, [MIDDLEHAND]: 30, [REARHAND]: 20 };

// The table of one hand at `version` after the words `said` in this order.
const saidAt = (version: number, ...said: { seat: number; word: Word }[]): Table =>
    table(version, EVERY_HAND_DEALT, { kontra: kontraWith({ said }) });
const KONTRA = { seat: MIDDLEHAND, word: "kontra" } as const;
const RE = { seat: FOREHAND, word: "re" } as const;

// How far down the page a play drives its part at most; negative for a part driven upwards.
const furthestDown = ({ frames }: Played): number => {
    const downs = frames.map(({ transform }) =>
        Number(/translate\([^,]+, (-?[\d.]+)px\)/.exec(String(transform))?.[1]),
    );
    return downs.reduce((furthest, down) => (Math.abs(down) > Math.abs(furthest) ? down : furthest), 0);
};

// A page as a look marks it: the table, each chair's portrait and its coaster, showing a hand in which no word is said
// unless the test shows another table or none. The look marks a word's stamp and a ring's cowbell as the scene holds
// them, unless the test draws later.
interface Stage {
    readonly table: Drawn;
    readonly chairs: ReadonlyMap<number, Drawn>;
    readonly coasters: ReadonlyMap<number, Drawn>;
    readonly stamps: Map<number, Drawn>;
    readonly cowbells: Map<number, Drawn>;
    readonly buzz: ReturnType<typeof vi.fn>;
    readonly showing: (shown: Table | null, look?: { draws: boolean }) => void;
    readonly ringing: (seats: readonly number[], look?: { draws: boolean }) => void;
    readonly tapping: (taps: number) => void;
    readonly moving: (set: MotionSet | undefined) => void;
    readonly draw: () => void;
}

let stop: (() => void) | undefined;

// What the page holds: the table shown, the chairs that ring, the coaster taps counted and the set the stage moves in.
interface Held {
    shown: Table | null;
    ringing: readonly number[];
    taps: number;
    set: MotionSet | undefined;
}

// The places a look marks before any moment: the table, each chair's portrait and each coaster but the `coasterless`.
function markedPlaces(coasterless: readonly number[]): Pick<Stage, "table" | "chairs" | "coasters"> {
    const table = drawnAt({ x: 200, y: 400, width: 400, turn: 0 });
    mark(table, { role: "table" });
    const chairs = new Map(SEATS.map((seat) => [seat, drawnAt({ x: 60 * seat, y: 120, width: 50, turn: 0 })]));
    for (const [seat, chair] of chairs) mark(chair, { role: "chair", seat });
    const coasters = new Map(
        SEATS.filter((seat) => !coasterless.includes(seat)).map((seat) => [
            seat,
            drawnAt({ x: 60 * seat, y: 160, width: COASTER_HEIGHTS[seat] as number, turn: 0 }),
        ]),
    );
    for (const [seat, coaster] of coasters) mark(coaster, { role: "chair", seat }, "coaster");
    return { table, chairs, coasters };
}

// Marks, as a look does, the stamp of each word said and the cowbell of each ring the page holds.
function drawParts(held: Held, stamps: Map<number, Drawn>, cowbells: Map<number, Drawn>): void {
    for (const { seat } of held.shown?.hand?.playing?.kontra?.said ?? []) {
        if (stamps.has(seat)) continue;
        stamps.set(seat, drawnAt({ x: 60 * seat, y: 140, width: 40, turn: -12 }));
        mark(stamps.get(seat) as Drawn, { role: "chair", seat }, "stamp");
    }
    for (const seat of held.ringing) {
        if (cowbells.has(seat)) continue;
        cowbells.set(seat, drawnAt({ x: 60 * seat, y: 90, width: 80, turn: 0 }));
        mark(cowbells.get(seat) as Drawn, { role: "chair", seat }, "cowbell");
    }
    flushSync();
}

function stage({ coasterless = [], ...first }: Partial<Held> & { coasterless?: readonly number[] } = {}): Stage {
    const held = $state<Held>({ shown: saidAt(1), ringing: [], taps: 0, set: MOVING, ...first });
    const places = markedPlaces(coasterless);
    const stamps = new Map<number, Drawn>();
    const cowbells = new Map<number, Drawn>();
    const buzz = vi.fn();
    const draw = (): void => {
        drawParts(held, stamps, cowbells);
    };
    draw();
    stop = $effect.root(() => {
        chairMoments({
            specs: SPECS,
            table: () => held.shown,
            chairs: () => SEATS.map((seat) => ({ seat, grumble: held.ringing.includes(seat) ? "Hetz nicht!" : null })),
            coasterTaps: () => held.taps,
            motion: () => held.set,
            buzz,
        });
    });
    flushSync();
    const hold = (change: Partial<Held>, look = { draws: true }): void => {
        Object.assign(held, change);
        flushSync();
        if (look.draws) draw();
    };
    return {
        ...places,
        stamps,
        cowbells,
        buzz,
        draw,
        showing: (shown, look) => {
            hold({ shown }, look);
        },
        ringing: (ringing, look) => {
            hold({ ringing }, look);
        },
        tapping: (taps) => {
            hold({ taps });
        },
        moving: (set) => {
            hold({ set });
        },
    };
}

afterEach(() => {
    stop?.();
    takeAllAway();
});

describe("a word this page saw arrive", () => {
    it("slams its stamp down at the sayer's chair once and jolts the table once, as a movement added to it", () => {
        const { showing, stamps, table: felt, chairs, buzz } = stage();

        showing(saidAt(2, KONTRA));
        showing(saidAt(3, KONTRA));

        expect(stamps.get(MIDDLEHAND)?.playing).toMatchObject([{ adds: false }]);
        expect(stamps.get(MIDDLEHAND)?.playing[0]?.frames[0]).toMatchObject({ opacity: 0 });
        expect(felt.playing).toMatchObject([{ adds: true }]);
        expect([...chairs.values()].flatMap(({ playing }) => playing)).toEqual([]);
        expect(buzz).toHaveBeenCalledOnce();
    });

    it("waits for the look to mark its stamp and then plays once", () => {
        const { showing, draw, stamps, table: felt } = stage();

        showing(saidAt(2, KONTRA), { draws: false });
        const before = felt.playing.length;
        draw();
        draw();

        expect(before).toBe(0);
        expect(stamps.get(MIDDLEHAND)?.playing).toHaveLength(1);
        expect(felt.playing).toHaveLength(1);
    });

    it("slams the later word's stamp at its own chair and adds its jolt to the first, which plays on", () => {
        const { showing, stamps, table: felt, buzz } = stage();

        showing(saidAt(2, KONTRA));
        showing(saidAt(3, KONTRA, RE));

        expect(stamps.get(MIDDLEHAND)?.playing).toHaveLength(1);
        expect(stamps.get(FOREHAND)?.playing).toHaveLength(1);
        expect(felt.playing).toMatchObject([{ adds: true }, { adds: true }]);
        expect(buzz).toHaveBeenCalledTimes(2);
    });

    it("is simply there on a stage that does not move, buzzes all the same, and never slams late", () => {
        const { showing, moving, stamps, table: felt, buzz } = stage({ set: undefined });

        showing(saidAt(2, KONTRA));
        moving(MOVING);

        expect(stamps.get(MIDDLEHAND)?.playing).toEqual([]);
        expect(felt.playing).toEqual([]);
        expect(buzz).toHaveBeenCalledOnce();
    });

    it.each([
        { name: "the table held when the moments were started", shown: saidAt(2, KONTRA), next: saidAt(3, KONTRA) },
        { name: "a table shown after none", shown: null, next: saidAt(2, KONTRA) },
    ])("plays and buzzes nothing for a word of $name", ({ shown, next }) => {
        const { showing, stamps, table: felt, buzz } = stage({ shown });

        showing(next);

        expect(stamps.get(MIDDLEHAND)?.playing).toEqual([]);
        expect(felt.playing).toEqual([]);
        expect(buzz).not.toHaveBeenCalled();
    });

    it.each([
        { name: "the next deal's auction", next: table(3, EVERY_HAND_DEALT) },
        { name: "a hand in play with no word said", next: saidAt(3) },
    ])("lets rest what a hand's words played once the page shows $name", ({ next }) => {
        const { showing, stamps, table: felt } = stage();
        showing(saidAt(2, KONTRA));

        showing(next);

        expect(stamps.get(MIDDLEHAND)?.playing).toEqual([]);
        expect(felt.playing).toEqual([]);
    });
});

describe("a ring this page saw arrive", () => {
    it("swings its cowbell in once and shakes its chair once, as a movement alone added to it", () => {
        const { ringing, cowbells, chairs, table: felt } = stage();

        ringing([MIDDLEHAND]);
        ringing([MIDDLEHAND]);

        expect(cowbells.get(MIDDLEHAND)?.playing).toMatchObject([{ adds: false }]);
        expect(chairs.get(MIDDLEHAND)?.playing).toMatchObject([{ adds: true }]);
        expect(chairs.get(MIDDLEHAND)?.playing[0]?.frames.every((frame) => !("opacity" in frame))).toBe(true);
        expect(chairs.get(FOREHAND)?.playing).toEqual([]);
        expect(felt.playing).toEqual([]);
    });

    it("drops its cowbell in by the spec's share of the cowbell's own height", () => {
        const { ringing, cowbells } = stage();

        ringing([MIDDLEHAND]);

        expect(furthestDown((cowbells.get(MIDDLEHAND) as Drawn).playing[0] as Played)).toBeCloseTo(-0.5 * 80);
    });

    it("waits for the look to mark its cowbell and then plays once", () => {
        const { ringing, draw, cowbells, chairs } = stage();

        ringing([MIDDLEHAND], { draws: false });
        const before = chairs.get(MIDDLEHAND)?.playing.length;
        draw();
        draw();

        expect(before).toBe(0);
        expect(cowbells.get(MIDDLEHAND)?.playing).toHaveLength(1);
        expect(chairs.get(MIDDLEHAND)?.playing).toHaveLength(1);
    });

    it("swings nothing for a ring that was on when the moments were started", () => {
        const { ringing, cowbells, chairs } = stage({ ringing: [MIDDLEHAND] });

        ringing([MIDDLEHAND, FOREHAND]);

        expect(cowbells.get(MIDDLEHAND)?.playing).toEqual([]);
        expect(chairs.get(MIDDLEHAND)?.playing).toEqual([]);
        expect(cowbells.get(FOREHAND)?.playing).toHaveLength(1);
    });

    it("hangs still on a stage that does not move and never swings late", () => {
        const { ringing, moving, cowbells, chairs } = stage({ set: undefined });

        ringing([MIDDLEHAND]);
        moving(MOVING);

        expect(cowbells.get(MIDDLEHAND)?.playing).toEqual([]);
        expect(chairs.get(MIDDLEHAND)?.playing).toEqual([]);
    });

    it("ends only its own shake as it ends, so another motion of the chair plays on", () => {
        const { ringing, chairs, cowbells } = stage();
        const chair = chairs.get(MIDDLEHAND) as Drawn;
        chair.animate([{ transform: "translate(0px, 4px)" }], { duration: 300, composite: "add" });

        ringing([MIDDLEHAND]);
        const shaking = chair.playing.length;
        ringing([]);

        expect(shaking).toBe(2);
        expect(chair.playing).toHaveLength(1);
        expect(cowbells.get(MIDDLEHAND)?.playing).toEqual([]);
    });

    it("swings again for a chair that is rung again after its ring ended", () => {
        const { ringing, cowbells } = stage();

        ringing([MIDDLEHAND]);
        ringing([]);
        ringing([MIDDLEHAND]);

        expect(cowbells.get(MIDDLEHAND)?.playing).toHaveLength(1);
    });
});

describe("a coaster tap this page saw arrive", () => {
    it("hops every marked coaster once, upwards by the spec's share of its own height", () => {
        const { tapping, coasters, table: felt, chairs } = stage({ taps: 2, coasterless: [MIDDLEHAND] });

        tapping(3);

        expect([...coasters.keys()]).toEqual([FOREHAND, REARHAND]);
        for (const [seat, coaster] of coasters) {
            expect(coaster.playing).toMatchObject([{ adds: true }]);
            expect(furthestDown(coaster.playing[0] as Played)).toBeCloseTo(-0.3 * (COASTER_HEIGHTS[seat] as number), 0);
        }
        expect(felt.playing).toEqual([]);
        expect([...chairs.values()].flatMap(({ playing }) => playing)).toEqual([]);
    });

    it("adds a second tap's hop to the first, which plays on", () => {
        const { tapping, coasters } = stage();

        tapping(1);
        tapping(2);

        expect(coasters.get(FOREHAND)?.playing).toMatchObject([{ adds: true }, { adds: true }]);
    });

    it.each([
        { name: "the taps counted when the moments were started", taps: 4, next: 4 },
        { name: "a count that fell, as at another table", taps: 4, next: 0 },
    ])("hops nothing for $name", ({ taps, next }) => {
        const { tapping, coasters } = stage({ taps });

        tapping(next);

        expect([...coasters.values()].flatMap(({ playing }) => playing)).toEqual([]);
    });

    it("hops nothing on a stage that does not move, and nothing late", () => {
        const { tapping, moving, coasters } = stage({ set: undefined });

        tapping(1);
        moving(MOVING);

        expect([...coasters.values()].flatMap(({ playing }) => playing)).toEqual([]);
    });
});

describe("a stage that stops moving", () => {
    it("lets rest what a word, a ring and a tap still play", () => {
        const { showing, ringing, tapping, moving, table: felt, chairs, coasters, stamps, cowbells } = stage();
        showing(saidAt(2, KONTRA));
        ringing([FOREHAND]);
        tapping(1);

        moving(undefined);

        const parts = [felt, ...chairs.values(), ...coasters.values(), ...stamps.values(), ...cowbells.values()];
        expect(parts.flatMap(({ playing }) => playing)).toEqual([]);
    });

    it("lets rest the hop of every tap that still plays", () => {
        const { tapping, moving, coasters } = stage();
        tapping(1);
        tapping(2);

        moving(undefined);

        expect([...coasters.values()].flatMap(({ playing }) => playing)).toEqual([]);
    });

    it("ends only the hops that still play, never one of the many that have played out", () => {
        const { tapping, moving, coasters } = stage();
        for (const tap of [1, 2, 3]) {
            tapping(tap);
            playOut(...coasters.values());
        }
        tapping(4);
        tapping(5);

        moving(undefined);

        for (const coaster of coasters.values()) {
            expect(coaster.ended).toHaveLength(2);
            expect(coaster.playing).toEqual([]);
        }
    });

    it("ends the hop that still plays on each other coaster after one coaster's hop has played out", () => {
        const { tapping, moving, coasters } = stage();
        tapping(1);
        playOut(coasters.get(MIDDLEHAND) as Drawn);

        moving(undefined);

        for (const seat of [FOREHAND, REARHAND]) {
            expect(coasters.get(seat)?.ended).toHaveLength(1);
            expect(coasters.get(seat)?.playing).toEqual([]);
        }
    });

    it("swings nothing for the ring it stilled once it moves again", () => {
        const { ringing, moving, cowbells } = stage();
        ringing([FOREHAND]);

        moving(undefined);
        moving(MOVING);

        expect(cowbells.get(FOREHAND)?.playing).toEqual([]);
    });
});
