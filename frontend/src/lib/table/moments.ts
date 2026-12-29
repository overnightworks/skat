import { fade, move, whatPlaysOn, type Playing } from "#lib/takt/player.ts";
import type { Pose, Track } from "#lib/takt/timeline.ts";
import { partAt, PARTS, type Anchor, type Part } from "./anchors.ts";
import type { Shake } from "./animation.ts";

type AnyTrack = Track<Pose> | Track<number>;

/** The tracks of a timeline by the part each plays on; a track of another name plays on nothing. */
export type PartTracks = Readonly<Partial<Record<Part, AnyTrack>>>;

// A track of numbers says how much of its part shows; a track of poses moves it.
const shows = (track: AnyTrack): track is Track<number> => typeof track(0) === "number";

// What an ending cancels of a play, or calls off of a wait.
type Cancellable = Pick<Animation, "cancel">;

/**
 * Ends a moment on what it played on, so each rests where the look's sheet puts it. What a look marks in its place
 * since is another thing and plays on. Calling it ends it. One that answers what it `cancels` is asked that before
 * anything of the endings it is one with is cancelled; one without, as a call that calls off a wait is, is called
 * among the cancels.
 */
export interface Ending {
    (): void;
    readonly cancels?: () => readonly Cancellable[];
}

// The ending of everything `cancels` answers, all of it asked for before the first of it is cancelled: the page works
// its styles out once for the whole, where asking after a cancelled play makes it work them out again.
const endingOf = (cancels: () => readonly Cancellable[]): Ending =>
    Object.assign(
        () => {
            for (const played of cancels()) played.cancel();
        },
        { cancels },
    );

/** `endings` as one: every place is asked for what plays there before the first play is cancelled. */
export const together = (endings: readonly Ending[]): Ending =>
    endingOf(() => endings.flatMap((ending) => ending.cancels?.() ?? [{ cancel: ending }]));

/** Ends everything `playing` holds together and empties it. */
export function rest(playing: Ending[]): void {
    together(playing.splice(0))();
}

/** How a moment plays a part, and, said apart from how the play is composited, how it ends. */
export interface MomentPlaying extends Playing {
    /**
     * The play's ending cancels the animation it started alone, so every other motion on the place and inside it plays
     * on. Without it, the ending lets the place and everything in it rest.
     */
    readonly endsAlone?: boolean;
}

// Plays `track` on what a look marked for it and answers how to end it: nothing while no look marks it, and nothing for
// a part the timeline has no track for. Only a movement is drawn added: how much of a part shows takes its place in
// every play, since an added opacity would sum with the part's own. `finished` is called once the play has played out
// by itself, never when it is ended: its ending then has nothing left to end.
function play(
    marked: Element | undefined,
    track: AnyTrack | undefined,
    seconds: number,
    { endsAlone = false, ...playing }: MomentPlaying = {},
    finished?: () => void,
): Ending[] {
    if (marked === undefined || track === undefined) return [];
    const started = shows(track)
        ? fade(marked, track, seconds, { ...playing, composite: "replace" })
        : move(marked, track, seconds, playing);
    if (finished !== undefined) started.addEventListener("finish", finished, { once: true });
    return [endingOf(endsAlone ? () => [started] : () => whatPlaysOn(marked))];
}

/** Plays `track` for `seconds` on what a look marked for `anchor` itself; nothing while no look marks it. */
export function playAt(anchor: Anchor, track: AnyTrack, seconds: number, playing?: MomentPlaying): Ending {
    return together(play(partAt(anchor), track, seconds, playing));
}

/** Plays each of `tracks` for `seconds` on the part of its name marked at `anchor`; a part no look marked plays nothing. */
export function playPartsAt(anchor: Anchor, tracks: PartTracks, seconds: number, playing?: MomentPlaying): Ending {
    return together(PARTS.flatMap((part) => play(partAt(anchor, part), tracks[part], seconds, playing)));
}

/** Where at its place a jolt plays, and who hears of its end. */
export interface Shaking {
    /** The one part of the place the jolt plays on; without it, what a look marked for the place itself. */
    readonly part?: Part;
    /** Told the jolt's ending once the jolt has played out by itself, so who keeps what still plays can drop it. */
    readonly over?: (ending: Ending) => void;
}

/**
 * Plays a compiled jolt on what a look marked for `anchor`, or for one `part` of it: a movement of its own from the
 * jolt's first strike on, added to whatever else moves the place, and ended alone. Nothing while no look marks it.
 */
export function shakeAt(anchor: Anchor, { track, seconds, startsAfter }: Shake, { part, over }: Shaking = {}): Ending {
    const ending: Ending = together(
        play(partAt(anchor, part), track, seconds, { startsAfter, composite: "add", endsAlone: true }, () => {
            over?.(ending);
        }),
    );
    return ending;
}

/**
 * What a look marked for `anchor`, or for one `part` of it, now, as an identity alone, so a moment can play once on
 * each thing marked; nothing while no look marks it.
 */
export function markedAt(anchor: Anchor, part?: Part): object | undefined {
    return partAt(anchor, part);
}
