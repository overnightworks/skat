import { untrack } from "svelte";
import type { MotionSet } from "#lib/motionSets.ts";
import { dealtTimeline, type DealtCard } from "#lib/takt/deal.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { placeAt, type Anchor } from "./anchors.ts";
import { markedAt, playPartsAt, type Ending } from "./moments.ts";
import type { ChairScene } from "./scene.ts";

/** What the deal's moment reads of the page, each as it stands when it is asked. */
export interface DealReadings {
    /** Whether the stage deals now: from a deal this page saw until its cards have landed or the deal is ended. */
    readonly dealing: () => boolean;
    /** The motion set the stage moves in; none while it shows every table at once. */
    readonly motion: () => MotionSet | undefined;
    /** The game the cards are dealt in; none while no hand runs. */
    readonly game: () => string | null;
    /** The chairs as the page draws them, each with its place in the deal and the backs it holds. */
    readonly chairs: () => readonly Pick<ChairScene, "seat" | "mine" | "hand" | "faceDown">[];
    /** The viewer's own cards in the order they are drawn; none for a watcher. */
    readonly own: () => readonly Card[];
    /** How many cards of the skat lie on the felt. */
    readonly skat: () => number;
    /** Ends the stage's deal at once. */
    readonly end: () => void;
    /** Tells the stage that the cards leave the deck now, from where its deal lasts its whole length. */
    readonly leaves: () => void;
}

// A card of the deal where a look marks it, without the two places the page has yet to measure.
interface Laid extends Pick<DealtCard, "dealt" | "sides"> {
    readonly anchor: Anchor;
}

const DECK: Anchor = { role: "deck" };

const counted = (count: number): number[] => Array.from({ length: count }, (_, index) => index);

// Every card the page draws of a dealt table: the viewer's own face up, each other chair's as backs along its fan, and
// the skat's. A card is told by its seat and its place there, which every view counts alike.
function laidOut({ chairs, own, skat }: DealReadings): Laid[] {
    const hands = chairs().flatMap(({ seat, mine, hand, faceDown }): Laid[] => {
        if (hand === null) return [];
        const dealt = (index: number): Laid["dealt"] => ({ to: "hand", seat, position: hand.position, index });
        if (mine)
            return own().map((card, index) => ({
                anchor: { role: "held", card },
                dealt: dealt(index),
                sides: "turns-up",
            }));
        return counted(faceDown ?? 0).map((index) => ({
            anchor: { role: "back", seat, index },
            dealt: dealt(index),
            sides: "back",
        }));
    });
    const lying = counted(skat()).map((index): Laid => ({
        anchor: { role: "skat", index },
        dealt: { to: "skat", index },
        sides: "back",
    }));
    return [...hands, ...lying];
}

// The deal the stage is in: its game and the set it moves in. None while it deals nothing or shows every table at once.
function dealOn({ dealing, motion, game }: DealReadings): { set: MotionSet; game: string } | null {
    const [set, dealt] = [motion(), game()];
    return dealing() && set !== undefined && dealt !== null ? { set, game: dealt } : null;
}

// Deals every card a look has marked from the deck to where it rests. The places are all measured before the first
// card plays, so no measuring waits for a move to be drawn. A card no look has marked yet lies at once.
function deal(readings: DealReadings, set: MotionSet, game: string): Ending[] {
    const from = placeAt(DECK) as Place;
    const cards = laidOut(readings).flatMap((laid) => {
        const to = placeAt(laid.anchor);
        return to === undefined ? [] : [{ ...laid, from, to }];
    });
    return cards.map(({ anchor, ...card }) => {
        const { leavesAfter, seconds, tracks } = dealtTimeline(set, game, card);
        return playPartsAt(anchor, tracks, seconds, { startsAfter: leavesAfter });
    });
}

/**
 * The deal on a look that marks its deck and its cards: every card the look draws at rest lies on the dealer's deck and
 * flies from it to its place with its packet, in the set the stage moves in. It moves what the look draws and draws
 * nothing, so the composition starts it while it initialises, after the hands' moments, which let a card of the game
 * before rest first.
 *
 * It plays a deal only from its start: once the stage deals a game and the look has drawn the deck. It tells the stage
 * when the cards leave, so the last card lands as the stage's deal ends, however long the page took to draw the hand.
 * Every card rests
 * as soon as the stage deals no more, whether the last card has landed, a tap ended the deal or the stage stopped
 * moving. A deal that is already on when the moment is started, as after a look switch, is shown dealt and ended.
 */
export function dealMoments(readings: DealReadings): void {
    // The game the stage dealt when the page was last drawn: none while it dealt none, nothing before the first drawing.
    let dealt: string | null | undefined;
    let waitsForTheDeck = false;
    const playing: Ending[] = [];

    const rest = (): void => {
        for (const end of playing.splice(0)) end();
    };

    $effect(() => {
        const on = dealOn(readings);
        const before = dealt;
        dealt = on?.game ?? null;
        if (on === null) {
            waitsForTheDeck = false;
            rest();
            return;
        }
        if (before === undefined) {
            untrack(readings.end);
            return;
        }
        if (on.game !== before) {
            rest();
            waitsForTheDeck = true;
        }
        if (!waitsForTheDeck || markedAt(DECK) === undefined) return;
        waitsForTheDeck = false;
        playing.push(...untrack(() => deal(readings, on.set, on.game)));
        untrack(readings.leaves);
    });
}
