import { sampled, type Place, type Pose, type Track } from "./timeline.ts";

const FRAME_SECONDS = 1 / 60;
const MILLISECONDS = 1000;
const DEGREES_PER_RADIAN = 180 / Math.PI;
// A computed transform reads `none` or a matrix whose first two numbers are the cosine and the sine of its turn.
const MATRIX_START = /^matrix(?:3d)?\(([^,]+),([^,]+)/;

type Part = Pick<Animatable, "animate">;

function turnOf(transform: string): number {
    const matrix = MATRIX_START.exec(transform);
    return matrix === null ? 0 : Math.atan2(Number(matrix[2]), Number(matrix[1])) * DEGREES_PER_RADIAN;
}

/** Where an element is drawn: the middle of its box, its laid-out width and the turn it and the elements around it carry. */
export function placeOf(element: Element): Place {
    const box = element.getBoundingClientRect();
    let turn = 0;
    for (let each: Element | null = element; each !== null; each = each.parentElement)
        turn += turnOf(getComputedStyle(each).transform);
    return {
        x: box.left + box.width / 2,
        y: box.top + box.height / 2,
        width: Number.parseFloat(getComputedStyle(element).width),
        turn,
    };
}

/** How a part is played: whether it `stays` as its track ends, from which instant of its track it moves and how it waits until then, and whether one of its pseudo-elements is meant. */
export interface Playing {
    /** The part stays as its track ends until it is let rest or taken away; without it, it rests where the stylesheet puts it. */
    readonly stays?: boolean;
    /**
     * The seconds into its track at which the part first moves. Until then it waits as the track draws it at that
     * instant, never at its rest, and only the track from there on is drawn, so a part that leaves late costs no more
     * than one that leaves at once.
     */
    readonly startsAfter?: number;
    /**
     * A part that starts later waits beneath what already plays on it: until its own start that stays in effect, where
     * any other waiting part is drawn over it as its track starts.
     */
    readonly waitsBeneath?: boolean;
    readonly pseudoElement?: "::after";
    /**
     * How the part's motion meets what else moves it: it takes its place, or with `add` it is added to it, so several
     * motions of one part sum. What is added is a movement alone.
     */
    readonly composite?: "replace" | "add";
}

/** What plays on an element and on everything in it. */
export const whatPlaysOn = (element: Pick<Element, "getAnimations">): Animation[] =>
    element.getAnimations({ subtree: true });

/** Ends what still plays on an element and on everything in it, so each part rests where the stylesheet puts it. */
export function letRest(element: Pick<Element, "getAnimations">): void {
    for (const played of whatPlaysOn(element)) played.cancel();
}

// A part that waits for its start is drawn by its track's first look meanwhile, which only a fill backwards does; one
// that waits beneath what already plays has none, so it has no effect before it starts.
function fillOf(stays: boolean, waitsDrawn: boolean): FillMode {
    if (waitsDrawn) return stays ? "both" : "backwards";
    return stays ? "forwards" : "none";
}

const drawsAlike = (frame: Keyframe, other: Keyframe | undefined): boolean =>
    other !== undefined && frame.transform === other.transform && frame.opacity === other.opacity;

// A frame between two that draw as it does draws nothing: what two equal frames draw, a browser holds between them by
// itself. Such a frame is left out and each frame kept between the track's ends carries its instant, so a part that
// lies still for most of its track is given two frames for that time: a play costs the page by the frames it is given
// as it starts. A track that leaves no frame out is played as it is, its frames evenly spaced.
function withoutRepeats(frames: Keyframe[]): Keyframe[] {
    const last = frames.length - 1;
    const drawn = frames.flatMap((frame, index) =>
        drawsAlike(frame, frames[index - 1]) && drawsAlike(frame, frames[index + 1]) ? [] : [index],
    );
    if (drawn.length === frames.length) return frames;
    return drawn.map((index) => {
        const frame = frames[index] as Keyframe;
        return index === 0 || index === last ? frame : { ...frame, offset: index / last };
    });
}

function play<Look>(
    part: Part,
    drawn: { readonly track: Track<Look>; readonly frame: (look: Look) => Keyframe },
    seconds: number,
    { stays = false, startsAfter = 0, waitsBeneath = false, pseudoElement, composite = "replace" }: Playing,
): Animation {
    const lasts = seconds - startsAfter;
    const frames = sampled((since) => drawn.track(startsAfter + since), lasts, FRAME_SECONDS).map(drawn.frame);
    return part.animate(withoutRepeats(frames), {
        duration: lasts * MILLISECONDS,
        delay: startsAfter * MILLISECONDS,
        fill: fillOf(stays, startsAfter > 0 && !waitsBeneath),
        pseudoElement,
        composite,
    });
}

// The player writes transform and opacity alone, so the browser composes a moment without laying out or painting again.

const movedTo = ({ x, y, turn, wide, tall }: Pose): string =>
    `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) rotate(${turn.toFixed(1)}deg) scale(${wide.toFixed(3)}, ${tall.toFixed(3)})`;

/**
 * Moves a part along its track for `seconds` and answers what it started. A movement that is added is written as a
 * transform alone: an added opacity would sum with the part's own and show a dimmed part whole while it moves.
 */
export function move(part: Part, track: Track<Pose>, seconds: number, playing: Playing = {}): Animation {
    const frame =
        playing.composite === "add"
            ? (pose: Pose): Keyframe => ({ transform: movedTo(pose) })
            : (pose: Pose): Keyframe => ({ transform: movedTo(pose), opacity: pose.opacity });
    return play(part, { track, frame }, seconds, playing);
}

/**
 * Lets a part appear or fade along its track for `seconds`, wherever the stylesheet draws it, and answers what it
 * started. Its playing never adds: an added opacity would sum with the part's own.
 */
export function fade(
    part: Part,
    track: Track<number>,
    seconds: number,
    playing: Omit<Playing, "composite"> & { readonly composite?: "replace" } = {},
): Animation {
    return play(part, { track, frame: (opacity) => ({ opacity }) }, seconds, playing);
}
