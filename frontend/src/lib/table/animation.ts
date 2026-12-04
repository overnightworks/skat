import type { MotionSet } from "#lib/motionSets.ts";
import { KNOCK_GAP_SECONDS } from "#lib/reactionSounds.ts";
import { joltTimeline } from "#lib/takt/jolt.ts";
import { gripStoppingWithin, thrownAt } from "#lib/takt/land.ts";
import type { Fork } from "#lib/takt/seed.ts";
import { phase, type Place, type Pose, type Timeline, type Track } from "#lib/takt/timeline.ts";

// An animation as data: what a look draws for a moment of the table and how it moves, with no code in it. The types
// keep to the forms the wire's generator renders (every property present, no tuple, closed literal unions, unions told
// by one literal key), so a generated type can take their place without a spec changing. Every number is relative: a
// share, degrees, a count, or a length in the shapes' own box of 100 by 100, never pixels or seconds.

/** The colours a shape takes; the look's sheet owns what each is. */
export type Tone = "paper" | "edge" | "ink" | "ring" | "none";

/** The places a jolt shakes: the thrower's chair or the table. */
export type Shaken = "thrower" | "table";

/** How long a spec's phases last, which the motion set in force says: a throw is its flight and then its rest. */
export type Pace = "throw";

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
 * `from` of the rest until its end.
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
    | { law: "fade"; from: number };

/**
 * An animation: its shapes and the laws that move them. `from` and `to` name the places of the table a toss flies
 * between, which the page that plays it resolves from its own view: the thrower's chair, or the felt's near edge for a
 * thrower who has none, and where the shapes lie on the felt. A toss resolves no other place.
 */
export type AnimationSpec = { pace: Pace; from: "thrower"; to: "felt"; shapes: Shape[]; beats: Beat[] };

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

const LIES: Pose = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 };

const PHASES: Record<Pace, (set: MotionSet) => { readonly flight: number; readonly rest: number }> = {
    throw: (set) => ({ flight: set.emoteLandsSeconds, rest: set.emoteRestsSeconds }),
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
 * Compiles a spec for one page in the set in force. The shapes' timeline lasts the flight and the rest; the impact is
 * the flight's end, where the reaction's sound plays, and every jolt strikes first then. `draws` is the throw's own
 * fork of the game's seed, so every page draws the same spin. With no set in force nothing moves: the shapes lie at
 * once and no place is shaken.
 */
export function timelineOf(spec: AnimationSpec, measured: Measured, set: MotionSet | undefined, draws: Fork): Compiled {
    if (set === undefined) return { timeline: { seconds: 0, tracks: () => LIES }, jolts: [] };
    const phases = PHASES[spec.pace](set);
    const jolts = spec.beats.flatMap((beat): Shake[] => {
        const height = beat.law === "jolt" ? measured.heights[beat.on] : undefined;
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
                startsAfter: phases.flight,
                seconds: phases.flight + seconds,
                track: (at) => tracks(Math.max(0, at - phases.flight)),
            },
        ];
    });
    return {
        timeline: { seconds: phases.flight + phases.rest, tracks: posed(spec, measured, phases, draws) },
        jolts,
    };
}
