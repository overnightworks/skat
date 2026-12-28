import { untrack } from "svelte";
import { afterTheFrame } from "#lib/afterTheFrame.ts";
import type { MotionSet } from "#lib/motionSets.ts";
import {
    dealtTimeline,
    landingSlots,
    turnsInAWave,
    waveTimeline,
    type DealtCard,
    type OwnDealtCard,
} from "#lib/takt/deal.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { placeAt, type Anchor } from "./anchors.ts";
import { markedAt, playPartsAt, type Ending, type PartTracks } from "./moments.ts";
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
    /** Tells the stage that the cards leave the deck now, from where its deal lasts its whole length and deals its steps. */
    readonly leaves: () => void;
}

// A card of the deal where a look marks it, without the places the page has yet to measure. One of the viewer's own
// lands where a look marks `lands`, which is its own place unless the set mixes the places of his fan.
interface Laid extends Pick<DealtCard, "dealt" | "sides"> {
    readonly anchor: Anchor;
    readonly own?: { readonly card: Card; readonly lands: Anchor };
}

// A card a deal flies, where a look marks it and as the page measured it; one of the viewer's own carries its card.
interface Flown {
    readonly anchor: Anchor;
    readonly card: DealtCard;
    readonly own: OwnDealtCard | null;
}

// One of the viewer's own cards that turns over after its flight, where a look marks it.
interface Turned {
    readonly anchor: Anchor;
    readonly own: OwnDealtCard;
}

const DECK: Anchor = { role: "deck" };
// A card that is not seen where it rests.
const UNSEEN: PartTracks = { card: () => 0 };

const counted = (count: number): number[] => Array.from({ length: count }, (_, index) => index);

// Every card the page draws of a dealt table: the viewer's own, each other chair's as backs along its fan, and the
// skat's. A card is told by its seat and its place there, which every view counts alike; one of the viewer's own is
// dealt as the place of his fan it lands in.
function laidOut({ chairs, own, skat }: DealReadings, set: MotionSet, game: string): Laid[] {
    const hands = chairs().flatMap(({ seat, mine, hand, faceDown }): Laid[] => {
        if (hand === null) return [];
        const dealt = (index: number): Laid["dealt"] => ({ to: "hand", seat, position: hand.position, index });
        if (mine) {
            const cards = own();
            const slots = landingSlots(set, game, seat, cards.length);
            return cards.map((card, index) => {
                const slot = slots[index] as number;
                return {
                    anchor: { role: "held", card },
                    dealt: dealt(slot),
                    sides: "turns-up",
                    own: { card, lands: { role: "held", card: cards[slot] as Card } },
                };
            });
        }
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

// Every card a look has marked, measured: from the deck to where it lands and where it rests. The places are all
// measured before the first card plays, so no measuring waits for a move to be drawn. A card no look has marked yet,
// or whose landing place none has, lies at once.
function measured(laid: readonly Laid[]): Flown[] {
    const from = placeAt(DECK) as Place;
    return laid.flatMap(({ anchor, own, dealt, sides }): Flown[] => {
        const rests = placeAt(anchor);
        const to = own === undefined ? rests : placeAt(own.lands);
        if (rests === undefined || to === undefined) return [];
        const card = { dealt, sides, from, to, rests };
        return [{ anchor, card, own: own === undefined ? null : { ...card, card: own.card } }];
    });
}

// One deal as the moment plays it: its set and game, and how to end each part it plays and each frame it waits for.
interface Played {
    readonly readings: DealReadings;
    readonly set: MotionSet;
    readonly game: string;
    readonly playing: Ending[];
}

function rest(playing: Ending[]): void {
    for (const end of playing.splice(0)) end();
}

// The viewer's own cards, lying face down where they landed, turn over and sort. That is played two frames after their
// flights, since the wait for it starts inside a frame's callback; each card waits beneath its flight, which stays in
// effect until the card turns.
function turnOver({ readings, set, game, playing }: Played, turned: readonly Turned[]): void {
    for (const { anchor, own } of turned) {
        const { turnsAfter, seconds, tracks } = waveTimeline(set, game, own);
        const waiting = { startsAfter: turnsAfter, stays: true, waitsBeneath: true };
        playing.push(playPartsAt(anchor, tracks, seconds, waiting));
    }
    readings.leaves();
}

// The cards fly, a frame after the hand was drawn: the hold on each ends as its flight takes over. An own card that
// waits for the wave stays as it landed until the wave plays over it. The places are measured while the holds still
// stand, since a hold moves nothing and a place read after a hold has ended makes the page work its styles out anew.
function fly(deal: Played): void {
    const { readings, set, game, playing } = deal;
    const cards = measured(laidOut(readings, set, game));
    rest(playing);
    const wave = turnsInAWave(set);
    for (const { anchor, card, own } of cards) {
        const { leavesAfter, seconds, tracks } = dealtTimeline(set, game, card);
        const leaving = { startsAfter: leavesAfter, stays: wave && own !== null };
        playing.push(playPartsAt(anchor, tracks, seconds, leaving));
    }
    const turned = wave ? cards.flatMap(({ anchor, own }): Turned[] => (own === null ? [] : [{ anchor, own }])) : [];
    if (turned.length === 0) {
        readings.leaves();
        return;
    }
    const turns = afterTheFrame(() => {
        turnOver(deal, turned);
    });
    playing.push(turns);
}

// The hand is drawn in this frame: each card is kept unseen where it rests until its flight is played. A hold ends
// alone, as a play that adds does: an ending that lets the whole place rest asks the page what plays in it, card by
// card, and each such question after an ending makes the page work its styles out anew.
function hold(deal: Played): void {
    const { readings, set, game, playing } = deal;
    for (const { anchor } of laidOut(readings, set, game))
        playing.push(playPartsAt(anchor, UNSEEN, 0, { stays: true, composite: "add" }));
    const flies = afterTheFrame(() => {
        fly(deal);
    });
    playing.push(flies);
}

/**
 * The deal on a look that marks its deck and its cards: every card the look draws at rest lies on the dealer's deck and
 * flies from it to its place with its packet, in the set the stage moves in. In a set that deals with a wave the
 * viewer's own cards land face down in mixed places of his fan, turn over along it and slide to their own. It moves
 * what the look draws and draws nothing, so the composition starts it while it initialises, after the hands' moments,
 * which let a card of the game before rest first.
 *
 * It plays a deal only from its start: once the stage deals a game and the look has drawn the deck. The frame that
 * draws the hand is the page's longest, so the deal costs it nothing but a hold: every card is kept unseen where it
 * rests, no place is read and no flight is drawn there. The flights are measured and played in the frame after, and
 * the wave and the sort two frames after that. It tells the stage that the cards leave once it has played its last
 * part, and once for a deal, so no part ends after the stage's deal and the stage deals no step before a card flies
 * nor one twice, however long the page took to draw the hand.
 *
 * Every card rests, and a frame it still waits for is called off, as soon as the stage deals no more, whether the last
 * card has landed, a tap ended the deal or the stage stopped moving, and when the surface is taken down. A deal that
 * is already on when the moment is started, as after a look switch, is shown dealt and ended.
 */
export function dealMoments(readings: DealReadings): void {
    // The game the stage dealt when the page was last drawn: none while it dealt none, nothing before the first drawing.
    let dealt: string | null | undefined;
    let waitsForTheDeck = false;
    const playing: Ending[] = [];
    const restAll = (): void => {
        rest(playing);
    };

    $effect(() => {
        const on = dealOn(readings);
        const before = dealt;
        dealt = on?.game ?? null;
        if (on === null) {
            waitsForTheDeck = false;
            restAll();
            return;
        }
        if (before === undefined) {
            untrack(readings.end);
            return;
        }
        if (on.game !== before) {
            restAll();
            waitsForTheDeck = true;
        }
        if (!waitsForTheDeck || markedAt(DECK) === undefined) return;
        waitsForTheDeck = false;
        untrack(() => {
            hold({ readings, set: on.set, game: on.game, playing });
        });
    });

    $effect(() => restAll);
}
