import { fade, letRest, move, type Playing } from "#lib/takt/player.ts";
import type { Pose, Track } from "#lib/takt/timeline.ts";
import { partAt, PARTS, type Anchor, type Part } from "./anchors.ts";

type AnyTrack = Track<Pose> | Track<number>;

/** The tracks of a timeline by the part each plays on; a track of another name plays on nothing. */
export type PartTracks = Readonly<Partial<Record<Part, AnyTrack>>>;

// A track of numbers says how much of its part shows; a track of poses moves it.
const shows = (track: AnyTrack): track is Track<number> => typeof track(0) === "number";

function play(marked: Element | undefined, track: AnyTrack | undefined, seconds: number, playing?: Playing): void {
    if (marked === undefined || track === undefined) return;
    if (shows(track)) fade(marked, track, seconds, playing);
    else move(marked, track, seconds, playing);
}

/** Plays `track` for `seconds` on what a look marked for `anchor` itself; nothing while no look marks it. */
export function playAt(anchor: Anchor, track: AnyTrack, seconds: number, playing?: Playing): void {
    play(partAt(anchor), track, seconds, playing);
}

/** Plays each of `tracks` for `seconds` on the part of its name marked at `anchor`; a part no look marked plays nothing. */
export function playPartsAt(anchor: Anchor, tracks: PartTracks, seconds: number, playing?: Playing): void {
    for (const part of PARTS) play(partAt(anchor, part), tracks[part], seconds, playing);
}

/** Ends what plays at `anchor` and on its parts, so each rests where the look's sheet puts it. */
export function restAt(anchor: Anchor): void {
    for (const part of [undefined, ...PARTS]) {
        const marked = partAt(anchor, part);
        if (marked !== undefined) letRest(marked);
    }
}

/**
 * What a look marked for `anchor` now, as an identity alone, so a moment can play once on each thing marked; nothing
 * while no look marks it.
 */
export function markedAt(anchor: Anchor): object | undefined {
    return partAt(anchor);
}
