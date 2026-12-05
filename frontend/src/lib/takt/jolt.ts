import { mix, phase, smooth, spring, type Pose, type Timeline, type Track } from "./timeline.ts";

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

/**
 * How a part is slammed onto its place: the seconds it falls for, the share of its own size it comes down from, the
 * degrees it turns in by on the way down, and the share of its size it gives way by as it hits.
 */
export interface Slam {
    readonly fallSeconds: number;
    readonly fromSize: number;
    readonly fromTurn: number;
    readonly give: number;
}

// What a slammed part gives way by fades at this rate, whatever it is and however long it fell.
const GIVE_FADES_PER_SECOND = 20;
const GIVE_FADED_SECONDS = -Math.log(LEFT_AT_REST) / GIVE_FADES_PER_SECOND;

/**
 * The slam of a part: it comes down onto its place ever faster while it appears, gives way as it hits and settles at
 * the law's own rate. It lasts the fall and, for a part that gives way, until that has faded, and it ends at rest on
 * its place. Before its cue the part waits unseen at the size it falls from.
 */
export function slamTimeline({ fallSeconds, fromSize, fromTurn, give }: Slam): Timeline<Track<Pose>> {
    const seconds = fallSeconds + (give === 0 ? 0 : GIVE_FADED_SECONDS);
    return {
        seconds,
        tracks: (at) => {
            const fallen = phase(at, 0, fallSeconds) ** 2;
            const given =
                at >= fallSeconds && at < seconds ? give * Math.exp(-GIVE_FADES_PER_SECOND * (at - fallSeconds)) : 0;
            const size = mix(fromSize, 1, fallen) * (1 - given);
            return {
                x: 0,
                y: 0,
                turn: mix(fromTurn, 0, fallen),
                wide: size,
                tall: size,
                opacity: Math.min(1, phase(at, 0, fallSeconds) * 2),
            };
        },
    };
}

/**
 * How a hanging part swings in: the seconds its swing in takes, the seconds it rings out within, the degrees it swings
 * in from, whose sign is the side, and the pixels above its place it falls in from.
 */
export interface Swing {
    readonly swingSeconds: number;
    readonly ringingSeconds: number;
    readonly fromTurn: number;
    readonly fromAbove: number;
}

// A swinging part loses this much of its swing on the shared spring, so each side it reaches is nearer than the last.
const RING_DAMPING = 0.25;
// What a half swing leaves of the turn it started from, by which the swing in reaches past its hang.
const LEFT_OF_A_HALF_SWING = Math.exp((-Math.PI * RING_DAMPING) / Math.sqrt(1 - RING_DAMPING * RING_DAMPING));

/**
 * The swing of a hanging part about the point the stylesheet turns it on: it falls in from above and swings from one
 * side through its hang to the other over the swing, and from there it rings out in damped turns on the shared spring,
 * as fast as lets it hang still within the ringing. It lasts the swing and the ringing, and it ends as it hangs.
 */
export function swingTimeline({ swingSeconds, ringingSeconds, fromTurn, fromAbove }: Swing): Timeline<Track<Pose>> {
    const seconds = swingSeconds + ringingSeconds;
    const far = -fromTurn * LEFT_OF_A_HALF_SWING;
    const ring = {
        hertz: -Math.log(LEFT_AT_REST) / (RING_DAMPING * 2 * Math.PI * ringingSeconds),
        damping: RING_DAMPING,
    };
    const turned = (at: number): number => {
        if (at < swingSeconds) return mix(fromTurn, far, smooth(at / swingSeconds));
        return at < seconds ? far * (1 - spring(at - swingSeconds, ring)) : 0;
    };
    return {
        seconds,
        tracks: (at) => ({
            x: 0,
            y: fromAbove * (smooth(phase(at, 0, swingSeconds)) - 1),
            turn: turned(at),
            wide: 1,
            tall: 1,
            opacity: 1,
        }),
    };
}
