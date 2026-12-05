import { fade, letRest, move, type Playing } from "#lib/takt/player.ts";
import type { Pose, Track } from "#lib/takt/timeline.ts";
import { partAt, PARTS, type Anchor, type Part } from "./anchors.ts";
import type { Shake } from "./animation.ts";

type AnyTrack = Track<Pose> | Track<number>;

/** The tracks of a timeline by the part each plays on; a track of another name plays on nothing. */
export type PartTracks = Readonly<Partial<Record<Part, AnyTrack>>>;

// A track of numbers says how much of its part shows; a track of poses moves it.
const shows = (track: AnyTrack): track is Track<number> => typeof track(0) === "number";

/**
 * Ends a moment on what it played on, so each rests where the look's sheet puts it. What a look marks in its place
 * since is another thing and plays on.
 */
export type Ending = () => void;

// Plays `track` on what a look marked for it and answers how to end it: nothing while no look marks it, and nothing for
// a part the timeline has no track for. A play whose playing asks to add to what else moves its place ends alone, so
// every other motion on the place and inside it plays on; any other lets the place and everything in it rest. Only a
// movement is drawn added: how much of a part shows takes its place in every play, since an added opacity would sum
// with the part's own, yet the ending follows the playing asked for.
function play(marked: Element | undefined, track: AnyTrack | undefined, seconds: number, playing?: Playing): Ending[] {
    if (marked === undefined || track === undefined) return [];
    const started = shows(track)
        ? fade(marked, track, seconds, { ...playing, composite: "replace" })
        : move(marked, track, seconds, playing);
    if (playing?.composite === "add")
        return [
            () => {
                started.cancel();
            },
        ];
    return [
        () => {
            letRest(marked);
        },
    ];
}

const endingOn =
    (endings: readonly Ending[]): Ending =>
    () => {
        for (const end of endings) end();
    };

/** Plays `track` for `seconds` on what a look marked for `anchor` itself; nothing while no look marks it. */
export function playAt(anchor: Anchor, track: AnyTrack, seconds: number, playing?: Playing): Ending {
    return endingOn(play(partAt(anchor), track, seconds, playing));
}

/** Plays each of `tracks` for `seconds` on the part of its name marked at `anchor`; a part no look marked plays nothing. */
export function playPartsAt(anchor: Anchor, tracks: PartTracks, seconds: number, playing?: Playing): Ending {
    return endingOn(PARTS.flatMap((part) => play(partAt(anchor, part), tracks[part], seconds, playing)));
}

/**
 * Plays a compiled jolt on what a look marked for `anchor`, or for one `part` of it: a movement of its own from the
 * jolt's first strike on, added to whatever else moves the place, and ended alone. Nothing while no look marks it.
 */
export function shakeAt(anchor: Anchor, { track, seconds, startsAfter }: Shake, part?: Part): Ending {
    return endingOn(play(partAt(anchor, part), track, seconds, { startsAfter, composite: "add" }));
}

/**
 * What a look marked for `anchor` now, as an identity alone, so a moment can play once on each thing marked; nothing
 * while no look marks it.
 */
export function markedAt(anchor: Anchor): object | undefined {
    return partAt(anchor);
}
