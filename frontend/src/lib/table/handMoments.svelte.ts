import { untrack } from "svelte";
import type { MotionSet } from "#lib/motionSets.ts";
import { carryTimeline, slideTimeline, type HandSet, type Sides } from "#lib/takt/handling.ts";
import type { Place } from "#lib/takt/timeline.ts";
import { includesCard, type Card } from "../../routes/(start)/tables.ts";
import { placeAt, type Anchor } from "./anchors.ts";
import type { PlacesBefore } from "./heldPlaces.svelte.ts";
import { markedAt, playAt, playPartsAt, type Ending } from "./moments.ts";

/** What the hands' moments read of the page, each as it stands when it is asked. */
export interface HandReadings {
    /** The game the cards are held in, from its deal on; none while no hand runs. */
    readonly game: () => string | null;
    /** The viewer's own cards in the order they are drawn; none for a watcher. */
    readonly own: () => readonly Card[];
    /** The cards of every other hand that lies open, in the order they are drawn. */
    readonly open: () => readonly Card[];
    /** How many cards of the skat lie on the felt. */
    readonly skat: () => number;
    /** How many cards each other chair holds hidden, by its seat. */
    readonly hidden: () => ReadonlyMap<number, number>;
    /** Where the held cards and the skat's stood before the drawing that changed them. */
    readonly placesBefore: PlacesBefore;
    /** The motion set the stage moves in; none while it shows every table at once. */
    readonly motion: () => MotionSet | undefined;
}

// What a look draws of the hands and the skat at one table.
interface Drawing {
    readonly game: string | null;
    readonly own: readonly Card[];
    readonly open: readonly Card[];
    readonly skat: number;
    readonly hidden: ReadonlyMap<number, number>;
}

// One thing a change of the drawing moves, once a look has marked it: it answers what ends the move, or nothing where
// the thing has no way to go.
interface Move {
    readonly anchor: Anchor;
    /** A slide ends when the next change measures the places anew; a carried card flies on through it. */
    readonly slides: boolean;
    readonly start: (to: Place) => Ending | undefined;
}

// A card that is drawn within this many pixels and degrees of where it stood has stayed.
const STAYS_WITHIN = 0.5;

const drawingOf = ({ game, own, open, skat, hidden }: HandReadings): Drawing => ({
    game: game(),
    own: own(),
    open: open(),
    skat: skat(),
    hidden: hidden(),
});

const told = ({ game, own, open, skat, hidden }: Drawing): string =>
    JSON.stringify([game, own, open, skat, [...hidden]]);

const stayed = (from: Place, to: Place): boolean =>
    [from.x - to.x, from.y - to.y, from.turn - to.turn].every((off) => Math.abs(off) < STAYS_WITHIN);

// A held card slides from where it stood to where it rests now; one that rests where it stood plays nothing.
const sliding =
    (set: HandSet, seed: string) =>
    (card: Card, from: Place): Move => {
        const anchor: Anchor = { role: "held", card };
        return {
            anchor,
            slides: true,
            start: (to) => {
                if (stayed(from, to)) return undefined;
                const { tracks, seconds } = slideTimeline(set, seed, { card, from, to });
                return playAt(anchor, tracks.card, seconds);
            },
        };
    };

// A card is carried to where it rests from the place `leaves` answers once the look has drawn it; one with no place
// to leave from plays nothing.
const carrying =
    (set: HandSet, seed: string) =>
    (anchor: Anchor, leaves: () => Place | undefined, sides: Sides, index: number): Move => ({
        anchor,
        slides: false,
        start: (to) => {
            const from = leaves();
            if (from === undefined) return undefined;
            const { tracks, seconds } = carryTimeline(set, seed, { from, to, sides, index });
            return playPartsAt(anchor, tracks, seconds);
        },
    });

// What one change of the drawing moves in `set`. A hand that changes always slides: every held card that was drawn
// before moves from where it stood. The skat taken is carried to whoever holds more cards for it: face up into the
// viewer's own hand, as backs onto another chair's fan. The skat put back is carried from whoever holds fewer: out of
// the own hand from where the cards that left stood, opening from edge-on so that it never shows a face, and from
// another chair's hidden cards as backs. A card that left for the trick is the trick's to move.
function movesOf(before: Drawing, now: Drawing, { placesBefore }: HandReadings, set: HandSet): Move[] {
    const [slide, carry] = [sliding(set, now.game as string), carrying(set, now.game as string)];
    const fewer = (seat: number, count: number): number => (before.hidden.get(seat) ?? count) - count;
    const taken = before.skat > 0 && now.skat === 0;
    const putBack = before.skat === 0 && now.skat > 0;

    const moves = [...now.own, ...now.open].flatMap((card) => {
        const stood = placesBefore.held(card);
        return stood === undefined ? [] : [slide(card, stood)];
    });
    if (taken) {
        const arrived = now.own.filter((card) => placesBefore.held(card) === undefined);
        moves.push(
            ...arrived.map((card, index) =>
                carry({ role: "held", card }, () => placesBefore.skat(index), "turns-up", index),
            ),
        );
        for (const [seat, count] of now.hidden) {
            for (let index = 0; index < -fewer(seat, count); index += 1) {
                const back: Anchor = { role: "back", seat, index: count + fewer(seat, count) + index };
                moves.push(carry(back, () => placesBefore.skat(index), "back", index));
            }
        }
    }
    if (putBack) {
        const left = before.own.filter((card) => !includesCard(now.own, card));
        const gave = [...now.hidden].find(([seat, count]) => fewer(seat, count) > 0)?.[0];
        for (let index = 0; index < now.skat; index += 1) {
            const pressed = left[index];
            const fromTheFan = (): Place | undefined =>
                gave === undefined ? undefined : placeAt({ role: "backs", seat: gave });
            moves.push(
                pressed === undefined
                    ? carry({ role: "skat", index }, fromTheFan, "back", index)
                    : carry({ role: "skat", index }, () => placesBefore.held(pressed), "back-from-edge", index),
            );
        }
    }
    return moves;
}

/**
 * The moments of the hands and the skat on a look that marks them, each read from two drawings of the page: the skat's
 * cards are carried to the hand that takes them and back from the hand that puts two down, and every hand whose cards
 * change slides into its new order. They move what the look draws at rest and draw nothing, so the composition starts
 * them while it initialises. The first drawing, a new game and a stage that does not move show every card at rest, and
 * a stage that stops moving lets rest what plays.
 */
export function handMoments(readings: HandReadings): void {
    let shown: Drawing | undefined;
    let waiting: Move[] = [];
    const sliding: Ending[] = [];
    const carried: Ending[] = [];

    const rest = (playing: Ending[]): void => {
        for (const end of playing.splice(0)) end();
    };

    $effect(() => {
        const now = drawingOf(readings);
        const set = readings.motion()?.hand;
        const before = shown;
        if (before === undefined || told(before) !== told(now)) {
            shown = now;
            // A card that still slides is measured where it rests, so its slide ends before the places are read anew.
            rest(sliding);
            const sameGame = before !== undefined && now.game !== null && before.game === now.game;
            if (!sameGame) rest(carried);
            waiting = sameGame && set !== undefined ? movesOf(before, now, readings, set) : [];
        }
        if (set === undefined) {
            rest(sliding);
            rest(carried);
            waiting = [];
            return;
        }
        waiting = waiting.filter((move) => {
            if (markedAt(move.anchor) === undefined) return true;
            const end = untrack(() => move.start(placeAt(move.anchor) as Place));
            if (end !== undefined) (move.slides ? sliding : carried).push(end);
            return false;
        });
    });
}
