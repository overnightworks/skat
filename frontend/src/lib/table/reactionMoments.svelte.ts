import { untrack } from "svelte";
import type { MotionSet } from "#lib/motionSets.ts";
import { fork } from "#lib/takt/seed.ts";
import { spokenName, spokenOf, type Thrown } from "../../routes/(start)/reaction.ts";
import { boxAt, placeAt, type Anchor } from "./anchors.ts";
import { lieOf, timelineOf, type AnimationSpec, type Measured, type Shaken } from "./animation.ts";
import { markedAt, playAt, type Ending } from "./moments.ts";
import type { Emote } from "./scene.ts";

/** What the reactions' moment reads of the page, each as it stands when it is asked. */
export interface ReactionReadings {
    /** The throws that fly or lie now, each for as long as it stays. */
    readonly flying: () => readonly Thrown[];
    /** The look's built-in spec of each emote. */
    readonly specs: Readonly<Record<Emote, AnimationSpec>>;
    /** The seed of the game the table plays, which every page reads alike. */
    readonly seed: () => string;
    /** The motion set the stage moves in; none while it shows every table at once. */
    readonly motion: () => MotionSet | undefined;
}

/** A throw that lies on the felt: its number, its emote and word, and where it lies. */
export interface LyingThrow {
    readonly number: number;
    readonly emote: Emote;
    readonly word: string;
    /** Its middle in shares of the felt's box as the page shows it, across and down. */
    readonly x: number;
    readonly y: number;
    /** The degrees it lies turned by. */
    readonly turn: number;
}

/** What the reactions' moment tells the scene: the throws that lie, and the sentence of the latest throw while it stays. */
export interface ReactionTalk {
    readonly thrown: readonly LyingThrow[];
    readonly sentence: string | null;
}

// Where a throw may land, in shares of the felt's box: around the felt's middle, where the trick and the skat lie, and
// below the far chairs. Throws that follow each other take different ones, so six at once lie apart.
const SLOTS = [
    { x: 0.2, y: 0.47 },
    { x: 0.8, y: 0.47 },
    { x: 0.31, y: 0.27 },
    { x: 0.69, y: 0.27 },
    { x: 0.25, y: 0.66 },
    { x: 0.75, y: 0.66 },
] as const;
// A throw lands off its slot by at most this share of the felt's box, each way.
const JITTER = 0.025;

const FELT: Anchor = { role: "felt" };
const TABLE: Anchor = { role: "table" };

// Where a throw lies comes from the game's seed and the throw's number alone, so every seat and a reload draw it alike.
function landingOf(seed: string, number: number): Pick<LyingThrow, "x" | "y"> {
    const slot = SLOTS[number % SLOTS.length] as (typeof SLOTS)[number];
    const draws = fork(seed, `reaction/${String(number)}`);
    return { x: slot.x + draws.between(-JITTER, JITTER), y: slot.y + draws.between(-JITTER, JITTER) };
}

/**
 * The reactions on a look that draws thrown things: every throw this page saw arrive is drawn where it lands, flies
 * there from its thrower's chair in the set the stage moves in, and shakes the places its spec names. It lists what
 * the look draws and moves what the look marks; a throw stays exactly as long as it is among the flying ones.
 *
 * A throw already flying when the moment is started, as after a reload or a look switch, is over and is not shown. A
 * throw is played once, as its drawing is marked: on a stage that does not move then, which a hidden window is, it lies
 * at once for the rest of its stay and never flies late. When the stage stops moving, what still plays rests.
 */
export function reactionMoments(readings: ReactionReadings): ReactionTalk {
    const before = untrack(readings.flying).map(({ number }) => number);
    const seen = $derived(readings.flying().filter(({ number }) => !before.includes(number)));
    const specOf = (thrown: Thrown): AnimationSpec | undefined =>
        Object.hasOwn(readings.specs, thrown.reaction) ? readings.specs[thrown.reaction as Emote] : undefined;
    const draws = (thrown: Thrown, draw: string) => fork(readings.seed(), `reaction/${String(thrown.number)}/${draw}`);

    const lying = $derived(
        seen.flatMap((thrown): LyingThrow[] => {
            const spec = specOf(thrown);
            const turn = spec === undefined ? null : lieOf(spec, draws(thrown, "lie"));
            if (turn === null) return [];
            const emote = thrown.reaction as Emote;
            return [
                {
                    number: thrown.number,
                    emote,
                    word: spokenName(emote),
                    ...landingOf(readings.seed(), thrown.number),
                    turn,
                },
            ];
        }),
    );
    const sentence = $derived(spokenOf(seen.at(-1)) || null);

    // A watcher has no chair: her throw leaves the felt's near edge, and no chair of hers is shaken.
    const measured = ({ number, by_seat: seat }: Thrown): Measured => {
        const felt = boxAt(FELT);
        const chair: Anchor | null = seat === null ? null : { role: "chair", seat };
        const heights: Partial<Record<Shaken, number>> = { table: boxAt(TABLE)?.height };
        if (chair !== null) heights.thrower = boxAt(chair)?.height;
        return {
            start:
                chair === null ? felt && { x: felt.left + felt.width / 2, y: felt.top + felt.height } : placeAt(chair),
            landing: placeAt({ role: "thrown", number }),
            heights,
        };
    };

    const play = (thrown: Thrown, spec: AnimationSpec, set: MotionSet | undefined): Ending[] => {
        const { timeline, jolts } = timelineOf(spec, measured(thrown), set, draws(thrown, "toss"));
        const shaken: Record<Shaken, Anchor | null> = {
            thrower: thrown.by_seat === null ? null : { role: "chair", seat: thrown.by_seat },
            table: TABLE,
        };
        const flown =
            timeline.seconds > 0
                ? [
                      playAt({ role: "thrown", number: thrown.number }, timeline.tracks, timeline.seconds, {
                          stays: true,
                      }),
                  ]
                : [];
        const shakes = jolts.flatMap(({ on, track, seconds, startsAfter }) => {
            const place = shaken[on];
            return place === null ? [] : [playAt(place, track, seconds, { startsAfter, composite: "add" })];
        });
        return [...flown, ...shakes];
    };

    // What each throw this page has played still plays; a throw is in here from the instant it is played.
    let playing: { readonly number: number; readonly endings: Ending[] }[] = [];

    $effect(() => {
        const set = readings.motion();
        const stays = (played: number): boolean => seen.some(({ number }) => number === played);
        for (const { number, endings } of playing)
            if (set === undefined || !stays(number)) for (const end of endings.splice(0)) end();
        playing = playing.filter(({ number }) => stays(number));
        for (const thrown of seen) {
            const spec = specOf(thrown);
            if (spec === undefined || playing.some(({ number }) => number === thrown.number)) continue;
            const lies = lying.some(({ number }) => number === thrown.number);
            if (lies && markedAt({ role: "thrown", number: thrown.number }) === undefined) continue;
            playing.push({ number: thrown.number, endings: untrack(() => play(thrown, spec, set)) });
        }
    });

    return {
        get thrown() {
            return lying;
        },
        get sentence() {
            return sentence;
        },
    };
}
