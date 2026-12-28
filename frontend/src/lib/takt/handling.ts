import type { Card } from "../../routes/(start)/tables.ts";
import { drawnFrom, type Aloft } from "./aloft.ts";
import { cardFork, fork } from "./seed.ts";
import { mix, phase, shorterTurn, smooth, type Place, type Pose, type Timeline, type Track } from "./timeline.ts";

/** How a motion set carries a card by hand and lets the cards of a hand slide into their places. */
export interface HandSet {
    /** From the instant a carried card leaves to the instant it rests. */
    readonly carrySeconds: number;
    /** How high a carried card rises at the middle of its way, in card widths; a set without it carries flat and straight. */
    readonly arc: number;
    /** The share of its way at which a card that turns over stands edge-on; none in a set that turns no card over. */
    readonly turnsOverAt: number | null;
    /** How long a held card slides to its new place. */
    readonly slideSeconds: number;
    /** How much later the next card of one moment starts at most, so its cards never move as one. */
    readonly staggerSeconds: number;
}

/**
 * The sides a carried card shows on its way: its back all the way, its back as it opens from edge-on, or its back
 * first and its face once it has turned over.
 */
export type Sides = "back" | "back-from-edge" | "turns-up";

/** One flight of a card between two places the page measured, from the instant it leaves. */
export interface Flight {
    readonly from: Place;
    readonly to: Place;
    /** Where the flown element rests, for a flight that lands elsewhere; without it the element rests where it lands. */
    readonly rests?: Place;
    readonly sides: Sides;
    /** What tells this flight from every other of its game. Every view that shows it names it alike, and it names no card. */
    readonly label: string;
}

/** One card carried by hand between two places the page measured. */
export interface Carry extends Omit<Flight, "label" | "rests"> {
    /** Which of the cards that are carried together this is, counted from 0; every view counts them alike. */
    readonly index: number;
}

export interface CarryTracks {
    readonly card: Track<Pose>;
    /** How much of the card's back shows over its face. */
    readonly rear: Track<number>;
}

/** A card that lies at one place, face down, while its element rests at another. */
export interface TurnOver {
    readonly at: Place;
    readonly rests: Place;
}

/** A held card that slides from where it stood to where the stylesheet rests it now. */
export interface Slide {
    readonly card: Card;
    readonly from: Place;
    readonly to: Place;
}

// A carried card grows by this share per card width of height, as a thing does that comes nearer to the eye.
const NEARER_GROWS = 0.22;
// At the set's arc of one card width a carried card bows this many widths off the straight way and tilts this many degrees.
const BOW_REACH = 0.5;
const TILT_DEGREES = 16;
// A turn-over takes this share of the way, half of it before the card stands edge-on.
const TURN_LASTS = 0.44;
// A card that leaves edge-on has opened to its whole back after this share of its way.
const OPENS_WITHIN = 0.4;
// A card that turns in no set fades in over this share of its way.
const FADES_IN = 0.4;
// A sliding card hops over its neighbours by this share of the set's arc once it travels this many widths or more, and a
// lying card that turns over is lifted as high.
const HOP = 0.3;
const HOP_FULL_AT_WIDTHS = 2.5;
// A later card of one moment waits at least this share of the set's stagger longer than the one before it.
const STAGGER_AT_LEAST = 0.6;

// A hand moves a card off quickly and sets it down slowly.
const carried = (share: number): number => smooth(share ** 0.8);

// How much of its face a card shows as it turns over: its back, edge-on halfway, then its face.
const turnedOver = (turned: number): number => -Math.cos(Math.PI * turned);

/** How long a card of the set takes to turn over, carried or lying. */
export const turnOverSeconds = (hand: HandSet): number => TURN_LASTS * hand.carrySeconds;

/** How long a held card of the set takes at most to slide to its place, its own wait included. */
export const longestSlideSeconds = (hand: HandSet): number => hand.staggerSeconds + hand.slideSeconds;

// The card and its back as the page draws a card aloft whose element rests at `rests`.
const drawnTracks = (rests: Place, aloft: (seconds: number) => Aloft): CarryTracks => ({
    card: (seconds) => drawnFrom(rests, aloft(seconds)).card,
    rear: (seconds) => (aloft(seconds).facing <= 0 ? 1 : 0),
});

/**
 * A card flies from one place to another without touching the felt between them: it rises along the set's arc, bows a
 * little to one side and tilts as a hand would hold it, and settles into its place. What it shows on its way is the
 * flight's `sides`. It leaves at once, and no two labels fly alike. Its way over the page is the same wherever its
 * element rests.
 */
export function flightTimeline(
    hand: HandSet,
    seed: string,
    { from, to, rests = to, sides, label }: Flight,
): Timeline<CarryTracks> {
    const draws = fork(seed, label);
    const bow = hand.arc * BOW_REACH * draws.between(-1, 1) * to.width;
    const tilt = hand.arc * TILT_DEGREES * draws.between(-1, 1);
    const away = { x: from.x - to.x, y: from.y - to.y };
    const length = Math.hypot(away.x, away.y) || 1;
    const turn = shorterTurn(to.turn, from.turn);
    // Where a card that shows both sides stands edge-on; a set that turns none over shows its face all the way.
    const turnsAt = sides === "turns-up" ? hand.turnsOverAt : null;

    function facing(flown: number): number {
        if (sides === "back") return -1;
        if (sides === "back-from-edge") return -smooth(phase(flown, 0, OPENS_WITHIN));
        return turnsAt === null ? 1 : turnedOver(phase(flown, turnsAt - TURN_LASTS / 2, TURN_LASTS));
    }

    function aloft(seconds: number): Aloft {
        const flown = phase(seconds, 0, hand.carrySeconds);
        const ahead = 1 - carried(flown);
        const air = Math.sin(Math.PI * carried(flown));
        const up = hand.arc * air;
        return {
            x: to.x + away.x * ahead - (away.y / length) * bow * air,
            y: to.y + away.y * ahead + (away.x / length) * bow * air,
            up,
            turn: to.turn + turn * ahead + tilt * air,
            size: (mix(to.width, from.width, ahead) / rests.width) * (1 + NEARER_GROWS * up),
            facing: facing(flown),
            shown: sides === "turns-up" && turnsAt === null ? phase(flown, 0, FADES_IN) : 1,
        };
    }

    return { seconds: hand.carrySeconds, tracks: drawnTracks(rests, aloft) };
}

/**
 * A card that lies face down turns over where it lies, as a carried card of the set turns over: lifted a little as a
 * hand takes it, edge-on halfway, then its face.
 */
export function turnOverTimeline(hand: HandSet, { at, rests }: TurnOver): Timeline<CarryTracks> {
    const lasts = turnOverSeconds(hand);

    function aloft(seconds: number): Aloft {
        const turned = phase(seconds, 0, lasts);
        return {
            x: at.x,
            y: at.y,
            up: hand.arc * HOP * Math.sin(Math.PI * turned),
            turn: at.turn,
            size: at.width / rests.width,
            facing: turnedOver(turned),
            shown: 1,
        };
    }

    return { seconds: lasts, tracks: drawnTracks(rests, aloft) };
}

/** A flight whose card lies where it starts until it leaves, `leavesAfter` seconds after the cue. */
export function lateFlightTimeline(
    hand: HandSet,
    seed: string,
    flight: Flight,
    leavesAfter: number,
): Timeline<CarryTracks> {
    const { seconds, tracks } = flightTimeline(hand, seed, flight);
    return {
        seconds: leavesAfter + seconds,
        tracks: {
            card: (since) => tracks.card(since - leavesAfter),
            rear: (since) => tracks.rear(since - leavesAfter),
        },
    };
}

/**
 * A card carried by hand from one place to another, as a flight between them: the card of a later `index` leaves a
 * beat later, and no two flights of a game are alike.
 */
export function carryTimeline(hand: HandSet, seed: string, { index, ...way }: Carry): Timeline<CarryTracks> {
    const label = `carry/${way.sides}/${String(index)}`;
    const waits = hand.staggerSeconds * index * fork(seed, `${label}/waits`).between(STAGGER_AT_LEAST, 1);
    return lateFlightTimeline(hand, seed, { ...way, label }, waits);
}

/**
 * A held card slides from where it stood to its new place, each card of a hand after its own short wait. One that
 * travels far hops over its neighbours along the set's arc; a set without an arc slides it flat.
 */
export function slideTimeline(hand: HandSet, seed: string, { card, from, to }: Slide): Timeline<{ card: Track<Pose> }> {
    const waits = cardFork(seed, card, "slide").between(0, hand.staggerSeconds);
    const away = { x: from.x - to.x, y: from.y - to.y };
    const far = Math.min(1, Math.hypot(away.x, away.y) / (HOP_FULL_AT_WIDTHS * to.width));
    const turn = shorterTurn(to.turn, from.turn);
    return {
        seconds: waits + hand.slideSeconds,
        tracks: {
            card: (seconds) => {
                const slid = smooth(phase(seconds, waits, hand.slideSeconds));
                return drawnFrom(to, {
                    x: to.x + away.x * (1 - slid),
                    y: to.y + away.y * (1 - slid),
                    up: hand.arc * HOP * far * Math.sin(Math.PI * slid),
                    turn: to.turn + turn * (1 - slid),
                    size: 1,
                    facing: 1,
                    shown: 1,
                }).card;
            },
        },
    };
}
