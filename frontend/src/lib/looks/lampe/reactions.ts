import type { AnimationSpec, Beat, ChairMomentSpecs, Shape } from "#lib/table/animation.ts";
import type { Emote } from "#lib/table/scene.ts";

// The six beer coasters people throw, as data of the animation format: a cardboard disc with a nibbled edge, a ring in
// the reaction's colour, a pencil doodle and the reaction's word. Every number is in the coaster's own box of 100 by
// 100 or relative, and no length of time stands here: a spec names its pace, and the motion set in force says how long
// it lasts.

const PENCIL = { fill: "none", stroke: "ink", width: 2.6, dash: null } satisfies Partial<Shape>;

// The cardboard: its nibbled edge, the disc, and the two rings.
const DISC: Shape[] = [
    { kind: "circle", cx: 50, cy: 50, r: 47.4, fill: "none", stroke: "paper", width: 2.4, dash: { on: 4.1, off: 4.2 } },
    { kind: "circle", cx: 50, cy: 50, r: 46.6, fill: "paper", stroke: "edge", width: 1, dash: null },
    { kind: "circle", cx: 50, cy: 50, r: 41, fill: "none", stroke: "ring", width: 3.2, dash: null },
    { kind: "circle", cx: 50, cy: 50, r: 37, fill: "none", stroke: "ring", width: 0.8, dash: { on: 2, off: 2.4 } },
];

const WORD: Shape = {
    kind: "text",
    x: 50,
    y: 84,
    size: 16,
    slot: "word",
    fill: "ring",
    stroke: "none",
    width: 0,
    dash: null,
};

const CROWN: Shape[] = [
    {
        kind: "path",
        commands: [
            { command: "M", x: 33.4, y: 53.5 },
            { command: "L", x: 36.3, y: 31.9 },
            { command: "L", x: 45, y: 42 },
            { command: "L", x: 50, y: 26.2 },
            { command: "L", x: 55, y: 42 },
            { command: "L", x: 63.7, y: 31.9 },
            { command: "L", x: 66.6, y: 53.5 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 33.4, y: 57.8 },
            { command: "L", x: 66.6, y: 57.8 },
        ],
        ...PENCIL,
    },
    { kind: "circle", cx: 50, cy: 46.3, r: 2.2, ...PENCIL },
    {
        kind: "path",
        commands: [
            { command: "M", x: 71.6, y: 27.6 },
            { command: "L", x: 73, y: 31.2 },
            { command: "L", x: 76.6, y: 32.6 },
            { command: "L", x: 73, y: 34.1 },
            { command: "L", x: 71.6, y: 37.7 },
            { command: "L", x: 70.2, y: 34.1 },
            { command: "L", x: 66.6, y: 32.6 },
            { command: "L", x: 70.2, y: 31.2 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
];

const FACE: Shape[] = [
    { kind: "circle", cx: 50, cy: 43.4, r: 17.3, ...PENCIL },
    {
        kind: "path",
        commands: [
            { command: "M", x: 41.4, y: 39.8 },
            { command: "Q", x1: 44.2, y1: 36.2, x: 47.1, y: 39.8 },
            { command: "M", x: 52.9, y: 39.8 },
            { command: "Q", x1: 55.8, y1: 36.2, x: 58.6, y: 39.8 },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 40.6, y: 47 },
            { command: "Q", x1: 50, y1: 57.1, x: 59.4, y: 47 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 68.7, y: 27.6 },
            { command: "L", x: 70.9, y: 29.8 },
            { command: "M", x: 71.6, y: 33.4 },
            { command: "L", x: 74.5, y: 33.4 },
        ],
        ...PENCIL,
    },
];

const FLASH: Shape[] = [
    {
        kind: "path",
        commands: [
            { command: "M", x: 55, y: 20.4 },
            { command: "L", x: 40.6, y: 44.9 },
            { command: "L", x: 50.7, y: 44.9 },
            { command: "L", x: 45, y: 65 },
            { command: "L", x: 62.2, y: 36.2 },
            { command: "L", x: 52.2, y: 36.2 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 31.3, y: 30.5 },
            { command: "L", x: 35.6, y: 33.4 },
            { command: "M", x: 29.8, y: 42 },
            { command: "L", x: 34.9, y: 42 },
            { command: "M", x: 68.7, y: 50.6 },
            { command: "L", x: 64.4, y: 48.5 },
            { command: "M", x: 70.2, y: 39.1 },
            { command: "L", x: 65.1, y: 39.1 },
        ],
        ...PENCIL,
    },
];

const FLAME: Shape[] = [
    {
        kind: "path",
        commands: [
            { command: "M", x: 50, y: 20.4 },
            { command: "C", x1: 55.8, y1: 29.8, x2: 65.1, y2: 36.2, x: 65.1, y: 47.8 },
            { command: "A", rx: 15.1, ry: 15.1, turn: 0, large: false, sweep: true, x: 34.9, y: 47.8 },
            { command: "C", x1: 34.9, y1: 40.6, x2: 39.2, y2: 37.7, x: 42.1, y: 31.2 },
            { command: "C", x1: 43.5, y1: 37.7, x2: 46.4, y2: 39.8, x: 48.6, y: 37.7 },
            { command: "C", x1: 46.4, y1: 31.9, x2: 47.1, y2: 25.4, x: 50, y: 20.4 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 50, y: 46.3 },
            { command: "C", x1: 53.6, y1: 49.9, x2: 55.8, y2: 52.8, x: 55.8, y: 56.4 },
            { command: "A", rx: 5.8, ry: 5.8, turn: 0, large: false, sweep: true, x: 44.2, y: 56.4 },
            { command: "C", x1: 44.2, y1: 52.8, x2: 47.1, y2: 50.6, x: 50, y: 46.3 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
];

const MUGS: Shape[] = [
    {
        kind: "path",
        commands: [
            { command: "M", x: 30.8, y: 36.7 },
            { command: "L", x: 40.6, y: 34.3 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 43.2, y: 35.8 },
            { command: "L", x: 47.4, y: 52.6 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 45.9, y: 55.2 },
            { command: "L", x: 36.1, y: 57.7 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 33.5, y: 56.1 },
            { command: "L", x: 29.3, y: 39.3 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 30.8, y: 36.7 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 43.9, y: 38.6 },
            { command: "L", x: 47.4, y: 37.8 },
            { command: "A", rx: 3.6, ry: 3.6, turn: 0, large: false, sweep: true, x: 49.2, y: 44.8 },
            { command: "L", x: 45.7, y: 45.6 },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 27.4, y: 37.6 },
            { command: "Q", x1: 28.9, y1: 32, x: 33.1, y: 33.9 },
            { command: "Q", x1: 34.9, y1: 29, x: 39.4, y: 32.3 },
            { command: "Q", x1: 42.4, y1: 29.4, x: 44.8, y: 33.2 },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 59.4, y: 34.3 },
            { command: "L", x: 69.2, y: 36.7 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 70.7, y: 39.3 },
            { command: "L", x: 66.5, y: 56.1 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 63.9, y: 57.7 },
            { command: "L", x: 54.1, y: 55.2 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 52.6, y: 52.6 },
            { command: "L", x: 56.8, y: 35.8 },
            { command: "A", rx: 2.2, ry: 2.2, turn: 0, large: false, sweep: true, x: 59.4, y: 34.3 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 56.1, y: 38.6 },
            { command: "L", x: 52.6, y: 37.8 },
            { command: "A", rx: 3.6, ry: 3.6, turn: 0, large: false, sweep: false, x: 50.8, y: 44.8 },
            { command: "L", x: 54.3, y: 45.6 },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 55.2, y: 33.2 },
            { command: "Q", x1: 59.2, y1: 29, x: 62, y: 32.7 },
            { command: "Q", x1: 65.8, y1: 29.2, x: 68.3, y: 34.3 },
            { command: "Q", x1: 72.3, y1: 33, x: 72.6, y: 37.6 },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 50, y: 21.8 },
            { command: "L", x: 50, y: 27.6 },
            { command: "M", x: 44.2, y: 24.7 },
            { command: "L", x: 46.4, y: 28.3 },
            { command: "M", x: 55.8, y: 24.7 },
            { command: "L", x: 53.6, y: 28.3 },
        ],
        ...PENCIL,
    },
];

const FIST: Shape[] = [
    {
        kind: "path",
        commands: [
            { command: "M", x: 40.6, y: 34.8 },
            { command: "L", x: 57.9, y: 34.8 },
            { command: "A", rx: 6.5, ry: 6.5, turn: 0, large: false, sweep: true, x: 64.4, y: 41.3 },
            { command: "L", x: 64.4, y: 49.9 },
            { command: "A", rx: 7.9, ry: 7.9, turn: 0, large: false, sweep: true, x: 56.5, y: 57.8 },
            { command: "L", x: 43.5, y: 57.8 },
            { command: "A", rx: 6.5, ry: 6.5, turn: 0, large: false, sweep: true, x: 37, y: 51.4 },
            { command: "L", x: 37, y: 38.4 },
            { command: "A", rx: 3.6, ry: 3.6, turn: 0, large: false, sweep: true, x: 40.6, y: 34.8 },
            { command: "Z" },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 46.4, y: 34.8 },
            { command: "L", x: 46.4, y: 41.3 },
            { command: "M", x: 52.2, y: 34.8 },
            { command: "L", x: 52.2, y: 41.3 },
            { command: "M", x: 57.9, y: 35.5 },
            { command: "L", x: 57.9, y: 41.3 },
        ],
        ...PENCIL,
    },
    {
        kind: "path",
        commands: [
            { command: "M", x: 31.3, y: 33.4 },
            { command: "Q", x1: 27, y1: 40.6, x: 31.3, y: 47.8 },
            { command: "M", x: 26.2, y: 29.8 },
            { command: "Q", x1: 19.8, y1: 40.6, x: 26.2, y: 51.4 },
        ],
        ...PENCIL,
    },
];

// A coaster is flicked from its thrower's chair, spins in the air, lands with a light shake of the table, lies and fades.
const FLIES: Beat[] = [
    {
        law: "toss",
        slide: 0.12,
        lift: 1.3,
        swell: 0.25,
        ease: 0.5,
        squash: 0.06,
        startSize: 0.5,
        spin: { least: 150, most: 230 },
        carry: { least: 4, most: 10 },
    },
    { law: "jolt", on: "table", strikes: 1, reach: 0.003, sway: 0.4 },
    { law: "rest", turn: { least: -25, most: 25 } },
    { law: "fade", from: 0.82 },
];

// A knock flies nowhere: the thrower's chair and the table are struck twice, each strike on one of the two knocks.
const KNOCKS: Beat[] = [
    { law: "jolt", on: "thrower", strikes: 2, reach: 0.09, sway: 0.2 },
    { law: "jolt", on: "table", strikes: 2, reach: 0.006, sway: 0.4 },
];

/** Lampe's built-in animation of each emote. */
export const reactions: Record<Emote, AnimationSpec> = {
    clap: { pace: "throw", from: "thrower", to: "felt", shapes: [...DISC, ...CROWN, WORD], beats: FLIES },
    laugh: { pace: "throw", from: "thrower", to: "felt", shapes: [...DISC, ...FACE, WORD], beats: FLIES },
    gasp: { pace: "throw", from: "thrower", to: "felt", shapes: [...DISC, ...FLASH, WORD], beats: FLIES },
    fire: { pace: "throw", from: "thrower", to: "felt", shapes: [...DISC, ...FLAME, WORD], beats: FLIES },
    cheers: { pace: "throw", from: "thrower", to: "felt", shapes: [...DISC, ...MUGS, WORD], beats: FLIES },
    knock: { pace: "throw", from: "thrower", to: "felt", shapes: [...DISC, ...FIST, WORD], beats: KNOCKS },
};

/**
 * Lampe's moments at a chair, which play on the parts the chair marks. A word's rubber stamp comes down from well
 * above, turning in to how it stands, gives way as it hits, and the table jolts. A nudge's cowbell drops in over the
 * chair from the left, swings through and rings out, and the chair shakes as it rings. A tapped coaster makes every
 * coaster hop up once.
 */
export const chairMoments: ChairMomentSpecs = {
    slam: {
        pace: "stamp",
        beats: [
            { law: "slam", on: "stamp", fromSize: 2.4, fromTurn: -14, give: 0.1 },
            { law: "jolt", on: "table", strikes: 1, reach: 0.008, sway: 0.4 },
        ],
    },
    swing: {
        pace: "bell",
        beats: [
            { law: "swing", on: "cowbell", fromTurn: -32, drop: 0.7 },
            { law: "jolt", on: "seat", strikes: 1, reach: 0.09, sway: 0.5 },
        ],
    },
    hop: { pace: "tap", beats: [{ law: "jolt", on: "coasters", strikes: 1, reach: -0.3, sway: 0 }] },
};
