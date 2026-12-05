import { RINGING_MILLISECONDS } from "#lib/bell.svelte.ts";
import type { MotionSet } from "#lib/motionSets.ts";
import { KNOCK_GAP_SECONDS } from "#lib/reactionSounds.ts";
import { joltTimeline, slamTimeline, swingTimeline } from "#lib/takt/jolt.ts";
import { gripStoppingWithin, thrownAt } from "#lib/takt/land.ts";
import type { Fork } from "#lib/takt/seed.ts";
import { phase, type Place, type Pose, type Timeline, type Track } from "#lib/takt/timeline.ts";

// An animation as data: what a look draws for a moment of the table and how it moves, with no code in it. The types
// keep to the forms the wire's generator renders (every property present, no tuple, closed literal unions, unions told
// by one literal key), so a generated type can take their place without a spec changing. Every number is relative: a
// share, degrees, a count, or a length in the shapes' own box of 100 by 100, never pixels or seconds.

/** The colours a shape takes; the look's sheet owns what each is. */
export type Tone = "paper" | "edge" | "ink" | "ring" | "none";

/**
 * The places a jolt shakes: the thrower's chair, the table, the chair a moment is about, which is its `seat`, or the
 * coaster at every chair.
 */
export type Shaken = "thrower" | "table" | "seat" | "coasters";

/** The parts a look marks at the chair a moment is about, which a slam or a swing moves: the stamp of the word said there and the cowbell that rings over it. */
export type Marked = "stamp" | "cowbell";

/**
 * How long a spec's phases last, which the motion set in force says: a throw is its flight and then its rest, a stamp
 * its fall, a bell its swing and then its ringing, and a tap the wait until a tapped thing moves. The first phase ends
 * at the impact, where the moment's sound plays.
 */
export type Pace = "throw" | "stamp" | "bell" | "tap";

/** A text the page fills in: the reaction's word. */
export type Slot = "word";

export type Span = { least: number; most: number };

export type Dash = { on: number; off: number };

export type PathCommand =
    | { command: "M"; x: number; y: number }
    | { command: "L"; x: number; y: number }
    | { command: "C"; x1: number; y1: number; x2: number; y2: number; x: number; y: number }
    | { command: "Q"; x1: number; y1: number; x: number; y: number }
    | { command: "A"; rx: number; ry: number; turn: number; large: boolean; sweep: boolean; x: number; y: number }
    | { command: "Z" };

export type Shape =
    | { kind: "path"; commands: PathCommand[]; fill: Tone; stroke: Tone; width: number; dash: Dash | null }
    | { kind: "circle"; cx: number; cy: number; r: number; fill: Tone; stroke: Tone; width: number; dash: Dash | null }
    | {
          kind: "text";
          x: number;
          y: number;
          size: number;
          slot: Slot;
          fill: Tone;
          stroke: Tone;
          width: number;
          dash: Dash | null;
      };

/**
 * One law of motion with its numbers. A `toss` flies the shapes from the thrower onto the felt over the whole
 * flight and slides them the rest: `slide` is the share of the rest by which the slide has stopped, `lift` the arc's
 * height in the shapes' own widths, `swell` and `squash` shares of their size, `ease` how far the flight slows toward
 * the felt, `startSize` the share of their size they leave with, `spin` the degrees they start turned off their lie and
 * `carry` the degrees past it that die with the slide. A `jolt` strikes a place at the flight's end and then at the
 * knock's gap: `reach` is a share of the place's height, down first or up first when negative, and `sway` the share of
 * the reach it moves sideways. A `rest` lets the shapes lie, turned within `turn`. A `fade` lets them go from the share
 * `from` of the rest until its end. A `slam` brings a marked part down onto its place over the pace's first phase and
 * lets it give way as it hits: `fromSize` is the share of its own size it starts at, `fromTurn` the degrees it turns
 * in by and `give` the share of its size it gives way by. A `swing` swings a marked part in about its top over the
 * first phase and rings it out over the second: `fromTurn` is the degrees it swings in from, whose sign is the side,
 * and `drop` the share of its own height it falls in from above.
 */
export type Beat =
    | {
          law: "toss";
          slide: number;
          lift: number;
          swell: number;
          ease: number;
          squash: number;
          startSize: number;
          spin: Span;
          carry: Span;
      }
    | { law: "jolt"; on: Shaken; strikes: number; reach: number; sway: number }
    | { law: "rest"; turn: Span }
    | { law: "fade"; from: number }
    | { law: "slam"; on: Marked; fromSize: number; fromTurn: number; give: number }
    | { law: "swing"; on: Marked; fromTurn: number; drop: number };

/**
 * An animation: its shapes and the laws that move them. `from` and `to` name the places of the table a toss flies
 * between, which the page that plays it resolves from its own view: the thrower's chair, or the felt's near edge for a
 * thrower who has none, and where the shapes lie on the felt. A toss resolves no other place.
 */
export type AnimationSpec = { pace: Pace; from: "thrower"; to: "felt"; shapes: Shape[]; beats: Beat[] };

/** A moment at a chair: the laws that move what a look marks there, in its pace. It draws no shapes and flies nowhere. */
export type ChairMomentSpec = { pace: Pace; beats: Beat[] };

/**
 * The moments a look plays at its chairs: the `slam` of the stamp as a word is said, the `swing` of the cowbell as a
 * chair is nudged, and the `hop` of the coasters as one is tapped.
 */
export type ChairMomentSpecs = { slam: ChairMomentSpec; swing: ChairMomentSpec; hop: ChairMomentSpec };

const numbers = (...written: number[]): string => written.join(" ");

function written(step: PathCommand): string {
    switch (step.command) {
        case "M":
        case "L":
            return step.command + numbers(step.x, step.y);
        case "C":
            return `C${numbers(step.x1, step.y1, step.x2, step.y2, step.x, step.y)}`;
        case "Q":
            return `Q${numbers(step.x1, step.y1, step.x, step.y)}`;
        case "A":
            return `A${numbers(step.rx, step.ry, step.turn, Number(step.large), Number(step.sweep), step.x, step.y)}`;
        case "Z":
            return "Z";
    }
}

/** A path's commands as the `d` an svg path takes. */
export const pathData = (commands: readonly PathCommand[]): string => commands.map(written).join("");

/** What a spec's roles measure on the page that plays it. */
export interface Measured {
    /** Where a toss leaves from; none while the page has not marked it. */
    readonly start: Pick<Place, "x" | "y"> | undefined;
    /** Where the shapes lie and how wide they are drawn; none for shapes the page does not draw. */
    readonly landing: Pick<Place, "x" | "y" | "width"> | undefined;
    /** How high each place a jolt shakes is drawn; none for a place the page has not marked. */
    readonly heights: Readonly<Partial<Record<Shaken, number>>>;
}

/** One jolt of a compiled spec: the place it shakes and its track, which moves from `startsAfter` until `seconds`. */
export interface Shake {
    readonly on: Shaken;
    readonly startsAfter: number;
    readonly seconds: number;
    readonly track: Track<Pose>;
}

/** A spec compiled for one page: the timeline of its shapes, measured from where they lie, and each of its jolts. */
export interface Compiled {
    readonly timeline: Timeline<Track<Pose>>;
    readonly jolts: readonly Shake[];
}

/** How high each place a spec's jolts shake and each part its laws move is drawn; none for one the page has not marked. */
export type Heights = Readonly<Partial<Record<Shaken | Marked, number>>>;

/** The marked parts of a spec compiled for one page: each part's track from the cue, and the seconds until the last has come to rest, none when nothing moves. */
export interface Moved {
    readonly seconds: number;
    readonly tracks: Readonly<Partial<Record<Marked, Track<Pose>>>>;
}

const LIES: Pose = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 };
const MILLISECONDS = 1000;

// A pace's phases in a set: the seconds from the cue to the impact, and the seconds that follow it, none for a pace of
// one phase. A bell rings for as long as its ring lasts, less its swing.
const PHASES: Record<Pace, (set: MotionSet) => { readonly first: number; readonly second: number }> = {
    throw: (set) => ({ first: set.emoteLandsSeconds, second: set.emoteRestsSeconds }),
    stamp: (set) => ({ first: set.stampLandsSeconds, second: 0 }),
    bell: (set) => ({
        first: set.bellRingsSeconds,
        second: RINGING_MILLISECONDS / MILLISECONDS - set.bellRingsSeconds,
    }),
    tap: (set) => ({ first: set.objectMovesSeconds, second: 0 }),
};

function beatOf<Law extends Beat["law"]>(spec: AnimationSpec, law: Law): Extract<Beat, { law: Law }> | undefined {
    return spec.beats.find((beat): beat is Extract<Beat, { law: Law }> => beat.law === law);
}

/** The degrees a spec's shapes lie turned by, drawn within its rest; none for a spec whose shapes lie nowhere. */
export function lieOf(spec: AnimationSpec, draws: Fork): number | null {
    const rest = beatOf(spec, "rest");
    return rest === undefined ? null : draws.between(rest.turn.least, rest.turn.most);
}

// How the shapes are drawn at each instant off their lie. Without a toss, or without both of its ends measured, they
// lie from the cue on.
function posed(
    spec: AnimationSpec,
    { start, landing }: Measured,
    { flight, rest }: { readonly flight: number; readonly rest: number },
    draws: Fork,
): Track<Pose> {
    const fade = beatOf(spec, "fade");
    const shown = (seconds: number): number =>
        fade === undefined ? 1 : 1 - phase(seconds, flight + fade.from * rest, (1 - fade.from) * rest);
    const toss = beatOf(spec, "toss");
    if (toss === undefined || start === undefined || landing === undefined)
        return (seconds) => ({ ...LIES, opacity: shown(seconds) });
    const side = draws.sign();
    const leaves = { turn: side * draws.between(toss.spin.least, toss.spin.most), size: toss.startSize };
    const carry = side * draws.between(toss.carry.least, toss.carry.most);
    const thrown = { ...toss, flightSeconds: flight, grip: gripStoppingWithin(toss.slide * rest) };
    const away = { x: start.x - landing.x, y: start.y - landing.y };
    return (seconds) => {
        const { ahead, up, turn, size } = thrownAt(thrown, leaves, carry, seconds);
        return {
            x: away.x * ahead,
            y: away.y * ahead - up * landing.width,
            turn,
            wide: size,
            tall: size,
            opacity: shown(seconds),
        };
    };
}

/**
 * Each jolt of a spec for one page in the set in force, on every place of its that `heights` measures: it strikes
 * first at the impact, the end of the pace's first phase. With no set in force no place is shaken.
 */
export function joltsOf(
    { pace, beats }: ChairMomentSpec,
    heights: Heights,
    set: MotionSet | undefined,
): readonly Shake[] {
    if (set === undefined) return [];
    const impact = PHASES[pace](set).first;
    return beats.flatMap((beat): Shake[] => {
        const height = beat.law === "jolt" ? heights[beat.on] : undefined;
        if (beat.law !== "jolt" || height === undefined) return [];
        const down = beat.reach * height;
        const { seconds, tracks } = joltTimeline({
            strikes: beat.strikes,
            gapSeconds: KNOCK_GAP_SECONDS,
            down,
            across: beat.sway * down,
        });
        return [
            {
                on: beat.on,
                startsAfter: impact,
                seconds: impact + seconds,
                track: (at) => tracks(Math.max(0, at - impact)),
            },
        ];
    });
}

/**
 * Compiles a spec for one page in the set in force. The shapes' timeline lasts the flight and the rest; the impact is
 * the flight's end, where the reaction's sound plays, and every jolt strikes first then. `draws` is the throw's own
 * fork of the game's seed, so every page draws the same spin. With no set in force nothing moves: the shapes lie at
 * once and no place is shaken.
 */
export function timelineOf(spec: AnimationSpec, measured: Measured, set: MotionSet | undefined, draws: Fork): Compiled {
    if (set === undefined) return { timeline: { seconds: 0, tracks: () => LIES }, jolts: [] };
    const { first: flight, second: rest } = PHASES[spec.pace](set);
    return {
        timeline: { seconds: flight + rest, tracks: posed(spec, measured, { flight, rest }, draws) },
        jolts: joltsOf(spec, measured.heights, set),
    };
}

/**
 * The marked parts a spec moves on one page in the set in force. A slam falls over the pace's first phase and hits at
 * the impact; a swing swings in over the first phase, rings at the impact and rings out over the second, and it moves
 * only a part whose height is measured, which it falls in by. With no set in force nothing moves.
 */
export function movedOf({ pace, beats }: ChairMomentSpec, heights: Heights, set: MotionSet | undefined): Moved {
    if (set === undefined) return { seconds: 0, tracks: {} };
    const { first, second } = PHASES[pace](set);
    const moved = beats.flatMap((beat): { readonly on: Marked; readonly timeline: Timeline<Track<Pose>> }[] => {
        if (beat.law === "slam") return [{ on: beat.on, timeline: slamTimeline({ ...beat, fallSeconds: first }) }];
        const height = beat.law === "swing" ? heights[beat.on] : undefined;
        if (beat.law !== "swing" || height === undefined) return [];
        const swing = {
            swingSeconds: first,
            ringingSeconds: second,
            fromTurn: beat.fromTurn,
            fromAbove: beat.drop * height,
        };
        return [{ on: beat.on, timeline: swingTimeline(swing) }];
    });
    return {
        seconds: Math.max(0, ...moved.map(({ timeline }) => timeline.seconds)),
        tracks: Object.fromEntries(moved.map(({ on, timeline }) => [on, timeline.tracks])),
    };
}
