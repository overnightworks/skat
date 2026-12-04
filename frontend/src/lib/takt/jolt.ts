import { mix, smooth, spring, type Pose, type Timeline, type Track } from "./timeline.ts";

/** How a place is shaken: how often it is struck, the seconds between two strikes, and how far a strike drives it, in pixels down and across. */
export interface Jolt {
    readonly strikes: number;
    readonly gapSeconds: number;
    readonly down: number;
    readonly across: number;
}

// A strike drives the place to its reach within this long; from there the place swings back to its rest.
const STRIKE_SECONDS = 0.03;
const SWING = { hertz: 9, damping: 0.35 };
// A swing has rung out once this share of its reach is left of it.
const LEFT_AT_REST = 0.002;
const RINGS_OUT_SECONDS = STRIKE_SECONDS - Math.log(LEFT_AT_REST) / (SWING.damping * 2 * Math.PI * SWING.hertz);

// The share of its reach a place stands off its rest `since` seconds after a strike that found it at `stood`.
function struck(since: number, stood: number): number {
    if (since < STRIKE_SECONDS) return mix(stood, 1, smooth(since / STRIKE_SECONDS));
    return since < RINGS_OUT_SECONDS ? 1 - spring(since - STRIKE_SECONDS, SWING) : 0;
}

/**
 * The jolt of a place: each strike drives it to its reach from wherever it stands, and it swings back on the shared
 * spring. It lasts from the first strike until the last has rung out, and it ends where it started.
 */
export function joltTimeline({ strikes, gapSeconds, down, across }: Jolt): Timeline<Track<Pose>> {
    const last = (strikes - 1) * gapSeconds;
    const driven = (seconds: number): number => {
        const latest = Math.min(strikes - 1, Math.floor(seconds / gapSeconds));
        let stood = 0;
        for (let strike = 0; strike < latest; strike += 1) stood = struck(gapSeconds, stood);
        return struck(seconds - latest * gapSeconds, stood);
    };
    return {
        seconds: last + RINGS_OUT_SECONDS,
        tracks: (seconds) => {
            const share = driven(seconds);
            return { x: across * share, y: down * share, turn: 0, wide: 1, tall: 1, opacity: 1 };
        },
    };
}
