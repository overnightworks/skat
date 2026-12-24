import type { Place } from "#lib/takt/timeline.ts";
import { marks, PARTS, type Anchor, type Part } from "./anchors.ts";

/** What a drawn thing was asked to play: its frames, its length, whether it stays as its track ends, and whether it is added to what else plays. */
export interface Played {
    readonly frames: Keyframe[];
    readonly milliseconds: number;
    readonly stays: boolean;
    readonly adds: boolean;
}

/**
 * An element a look could have drawn. It keeps what it is asked to play, instead of playing it, until that is ended or
 * played out, and it keeps each play it was asked to end.
 */
export type Drawn = HTMLElement & { readonly playing: Played[]; readonly ended: Played[] };

const RADIANS_PER_DEGREE = Math.PI / 180;
// The animation each play was started as, so a test can let it play out.
const animations = new WeakMap<Played, Animation>();

/** An element drawn at `place`, on the page until `takeAllAway`. */
export function drawnAt({ x, y, width, turn }: Place): Drawn {
    const playing: Played[] = [];
    const ended: Played[] = [];
    const element = Object.assign(document.createElement("span"), { playing, ended });
    document.body.append(element);
    const [across, down] = [Math.cos(turn * RADIANS_PER_DEGREE), Math.sin(turn * RADIANS_PER_DEGREE)];
    element.style.width = `${String(width)}px`;
    element.style.transform = `matrix(${String(across)}, ${String(down)}, ${String(-down)}, ${String(across)}, 0, 0)`;
    element.getBoundingClientRect = () =>
        ({ left: x - width / 2, top: y - width / 2, width, height: width }) as DOMRect;
    // As a browser's, an animation tells who listens when it has played out, and nobody when it is ended.
    const animationOf = (played: Played): Animation =>
        Object.assign(new EventTarget(), {
            cancel: () => {
                ended.push(played);
                if (playing.includes(played)) playing.splice(playing.indexOf(played), 1);
            },
        }) as unknown as Animation;
    element.animate = (frames, timing) => {
        const { duration, fill, composite } = timing as KeyframeAnimationOptions;
        const played = {
            frames: frames as Keyframe[],
            milliseconds: duration as number,
            stays: fill === "forwards" || fill === "both",
            adds: composite === "add",
        };
        playing.push(played);
        const started = animationOf(played);
        animations.set(played, started);
        return started;
    };
    // As a browser does, an element asked with its subtree answers what plays on everything drawn inside it too.
    element.getAnimations = (options) => [
        ...playing.map((played) => animations.get(played) as Animation),
        ...(options?.subtree === true ? [...element.children].flatMap((inside) => inside.getAnimations(options)) : []),
    ];
    return element;
}

/**
 * Lets everything each of `drawn` still plays play out, as a browser does when a play's time is up: only a play that
 * stays is played on, and each tells who listens that it has finished.
 */
export function playOut(...drawn: readonly Drawn[]): void {
    for (const { playing } of drawn) {
        const finished = playing.splice(0);
        playing.push(...finished.filter(({ stays }) => stays));
        for (const played of finished) (animations.get(played) as Animation).dispatchEvent(new Event("finish"));
    }
}

/** Everything the pieces in `drawn` are still asked to play. */
export const playingOn = (...drawn: Readonly<Record<string, Drawn>>[]): Played[] =>
    drawn.flatMap((each) => Object.values(each)).flatMap(({ playing }) => playing);

// The numbers a frame moves its piece by, in the order the player writes them.
const numbersOf = (frame: Keyframe | undefined): number[] =>
    [...String(frame?.transform).matchAll(/-?\d+(?:\.\d+)?/g)].map(Number);

/**
 * The numbers of the frame the first move a piece plays starts with, in the order the player writes them: how far
 * across and down the page off the place it rests at, its turn, and the shares of its width and of its height.
 */
export const startOf = (piece: Drawn): number[] => numbersOf(piece.playing[0]?.frames[0]);

/** How far across and down the page the first move a piece plays starts off the place it rests at. */
export const startsOff = (piece: Drawn): number[] => startOf(piece).slice(0, 2);

/** How far across and down the page a play ends off the place its piece rests at. */
export const endsOff = ({ frames }: Played): number[] => numbersOf(frames.at(-1)).slice(0, 2);

const unmarking: (() => void)[] = [];

/** Marks `element` for `anchor`, or for one `part` of it, as a look's attachment does; the answer takes the mark away. */
export function mark(element: Element, anchor: Anchor, part?: Part): () => void {
    const unmark = marks(anchor, part)(element) as () => void;
    unmarking.push(unmark);
    return unmark;
}

/** Marks `element` as a backdrop a call cuts its windows out of, as a look's attachment does; the answer takes the mark away. */
export function markBackdrop(element: HTMLElement): () => void {
    const unmark = marks({ role: "backdrop" })(element) as () => void;
    unmarking.push(unmark);
    return unmark;
}

/** Takes away everything a test drew and every mark it made. */
export function takeAllAway(): void {
    for (const unmark of unmarking.splice(0)) unmark();
    document.body.replaceChildren();
}

/** One thing as a look draws it: the element that rests at `place`, marked for `anchor`, and every part a look may mark in it. */
export function laidAt(anchor: Anchor, place: Place): Readonly<Record<"rests" | Part, Drawn>> {
    const drawn = {
        rests: drawnAt(place),
        card: drawnAt(place),
        shade: drawnAt(place),
        rear: drawnAt(place),
        name: drawnAt(place),
        stamp: drawnAt(place),
        cowbell: drawnAt(place),
        coaster: drawnAt(place),
    };
    mark(drawn.rests, anchor);
    for (const part of PARTS) mark(drawn[part], anchor, part);
    return drawn;
}
