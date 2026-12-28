import { POSITION_TOKENS } from "#lib/wire.ts";
import type { Card, Position } from "../../routes/(start)/tables.ts";
import {
    lateFlightTimeline,
    longestSlideSeconds,
    slideTimeline,
    turnOverSeconds,
    turnOverTimeline,
    type CarryTracks,
    type HandSet,
    type Sides,
} from "./handling.ts";
import { fork } from "./seed.ts";
import type { Place, Timeline } from "./timeline.ts";

/** How a motion set deals: the rhythm its packets leave the dealer's deck in. A card's flight is the set's carry. */
export interface DealSet {
    /** How much later the next packet leaves the deck. */
    readonly packetSeconds: number;
    /** How much longer the dealer takes before the skat and before each round after it. */
    readonly roundPauseSeconds: number;
}

/** What a deal plays of a motion set: its own rhythm and the set's carry. */
export interface DealingSet {
    readonly deal: DealSet;
    readonly hand: HandSet;
}

/**
 * One card of a deal as every view counts it: one of the ten a seat is dealt, counted along its fan, or one of the
 * skat's two. It names no card, so a view that sees only backs counts the same.
 */
export type Dealt =
    | { readonly to: "hand"; readonly seat: number; readonly position: Position; readonly index: number }
    | { readonly to: "skat"; readonly index: number };

/** One card a deal lays down in a view: from the deck to where it lands there, showing these sides on its way. */
export interface DealtCard {
    readonly dealt: Dealt;
    readonly from: Place;
    readonly to: Place;
    /** Where the card's element rests, for a card that lands elsewhere; without it the card rests where it lands. */
    readonly rests?: Place;
    /**
     * A card the viewer holds ends face up: it turns up on its way, or, in a set that deals with a wave, lands face
     * down and turns over after the last card has landed. Every other card shows its back all the way.
     */
    readonly sides: Extract<Sides, "back" | "turns-up">;
}

/**
 * One of the viewer's own cards as his page lays it down: dealt as the place of his fan it lands in, which names no
 * card, while the card and the place it rests at are his page's alone.
 */
export interface OwnDealtCard extends DealtCard {
    readonly card: Card;
    readonly rests: Place;
}

/** A dealt card's part of the deal: its tracks run from the deal's cue, and it lies on the deck until it leaves. */
export interface DealtFlight extends Timeline<Pick<CarryTracks, "card"> & Partial<CarryTracks>> {
    /** From the cue to the instant the card leaves the deck with its packet. */
    readonly leavesAfter: number;
}

/**
 * What one of the viewer's own cards plays after its flight in a set that deals with a wave: its tracks run from the
 * deal's cue, and it lies face down where it landed until it turns over.
 */
export interface DealtWave extends Timeline<CarryTracks> {
    /** From the cue to the instant the card begins to turn over. */
    readonly turnsAfter: number;
}

/**
 * The most parts a deal holds at once, a part that waits on the deck for its packet included. A deal moves every card
 * of the table where any other moment moves a handful, so it has a bound of its own: thirty-two cards and the backs of
 * the viewer's ten are within it, and what a deal gains besides has to fit.
 */
export const MOST_MOVING_AT_ONCE = 44;

/** What the dealer deals in turn, each a step of the deal: three cards to each hand, the skat's, four to each hand and three to each. */
export const PACKETS = [3, "skat", 4, 3] as const;

const CARDS_IN_A_HAND = PACKETS.reduce<number>((count, packet) => count + (packet === "skat" ? 0 : packet), 0);

// A round of the deal, with what was dealt before it: the packets, and the cards each hand holds by then.
interface Round {
    readonly toTheSkat: boolean;
    readonly pauses: number;
    readonly packets: number;
    readonly cards: number;
}

const ROUNDS: readonly Round[] = PACKETS.map((packet, pauses) => {
    const before = PACKETS.slice(0, pauses);
    return {
        toTheSkat: packet === "skat",
        pauses,
        packets: before.reduce<number>((count, each) => count + (each === "skat" ? 1 : POSITION_TOKENS.length), 0),
        cards: before.reduce<number>((count, each) => count + (each === "skat" ? 0 : each), 0),
    };
});

// Within a round the hands are dealt clockwise from Vorhand, the dealer's own last.
const packetLeavesAfter = (deal: DealSet, round: Round, turn: number): number =>
    round.pauses * deal.roundPauseSeconds + (round.packets + turn) * deal.packetSeconds;

function leavesAfter(deal: DealSet, dealt: Dealt): number {
    if (dealt.to === "skat") return packetLeavesAfter(deal, ROUNDS.find((round) => round.toTheSkat) as Round, 0);
    const round = ROUNDS.findLast((each) => !each.toTheSkat && each.cards <= dealt.index) as Round;
    return packetLeavesAfter(deal, round, POSITION_TOKENS.indexOf(dealt.position));
}

// From the cue to the instant the last card of a deal has landed.
const lastLandsAfter = ({ deal, hand }: DealingSet): number =>
    packetLeavesAfter(deal, ROUNDS.at(-1) as Round, POSITION_TOKENS.length - 1) + hand.carrySeconds;

// From the cue to the instant the last card of a whole fan has turned over in the wave.
const allTurnedAfter = (set: DealingSet): number =>
    lastLandsAfter(set) + (CARDS_IN_A_HAND - 1) * set.hand.staggerSeconds + turnOverSeconds(set.hand);

/**
 * Whether a set deals with a wave: the viewer's own cards land face down in mixed places of his fan, turn over one
 * after another once the last card of the deal has landed, and slide to their own places. It is exactly a set whose
 * hand turns cards over; any other flies each own card face up straight to its place.
 */
export const turnsInAWave = ({ hand }: DealingSet): boolean => hand.turnsOverAt !== null;

/**
 * How long a deal lasts in a set, from its cue until the last card rests, the wave and the sort of the viewer's own
 * cards included. It is the set's alone: no place, no seed and no view makes a deal longer, so the stage paces by it.
 */
export function dealSeconds(set: DealingSet): number {
    return turnsInAWave(set) ? allTurnedAfter(set) + longestSlideSeconds(set.hand) : lastLandsAfter(set);
}

/**
 * The seconds from a deal's cue at which each of its steps is over: as the next step's first packet leaves the deck,
 * and the last as the deal's last card has landed. The first step begins with the cue.
 */
export function stepsEndAfter(set: DealingSet): number[] {
    return [...ROUNDS.slice(1).map((round) => packetLeavesAfter(set.deal, round, 0)), lastLandsAfter(set)];
}

/**
 * The place of a seat's fan each of its `count` cards lands in, by the card's own place there. A set that deals with a
 * wave mixes them in an order drawn from the game's seed, which names no card; any other lands each card in its own.
 */
export function landingSlots(set: DealingSet, seed: string, seat: number, count: number): number[] {
    const places = Array.from({ length: count }, (_, index) => index);
    if (!turnsInAWave(set)) return places;
    const draws = fork(seed, `deal/${String(seat)}/slots`);
    const drawn = places.map(() => draws.between(0, 1));
    return places.toSorted((one, other) => (drawn[one] as number) - (drawn[other] as number));
}

/**
 * One card of a deal: it lies on the dealer's deck until its packet leaves, then flies to where it lands as the set
 * carries a card. The cards of a packet leave together, and each flies its own bow and tilt, drawn from the game's seed
 * by the seat and the place in its fan, which every view shows alike.
 */
export function dealtTimeline(
    set: DealingSet,
    seed: string,
    { dealt, from, to, rests, sides }: DealtCard,
): DealtFlight {
    const leaves = leavesAfter(set.deal, dealt);
    const whose = dealt.to === "skat" ? "skat" : String(dealt.seat);
    const label = `deal/${whose}/${String(dealt.index)}`;
    const own = sides === "turns-up";
    const shown = own && turnsInAWave(set) ? "back" : sides;
    const { seconds, tracks } = lateFlightTimeline(set.hand, seed, { from, to, rests, sides: shown, label }, leaves);
    // A card that is a back has no other side to show; an own card's back lies over its face.
    return { leavesAfter: leaves, seconds, tracks: own ? tracks : { card: tracks.card } };
}

/**
 * What one of the viewer's own cards does after its flight in a set that deals with a wave: it lies face down where
 * it landed, turns over a beat after its neighbour to the left once the deal's last card has landed, and slides to its
 * own place once every card of a fan has turned.
 */
export function waveTimeline(set: DealingSet, seed: string, { dealt, card, to, rests }: OwnDealtCard): DealtWave {
    const turnsAfter = lastLandsAfter(set) + dealt.index * set.hand.staggerSeconds;
    const slidesAfter = allTurnedAfter(set);
    const turn = turnOverTimeline(set.hand, { at: to, rests });
    const slide = slideTimeline(set.hand, seed, { card, from: to, to: rests });
    return {
        turnsAfter,
        seconds: slidesAfter + slide.seconds,
        tracks: {
            card: (since) =>
                since < slidesAfter ? turn.tracks.card(since - turnsAfter) : slide.tracks.card(since - slidesAfter),
            rear: (since) => turn.tracks.rear(since - turnsAfter),
        },
    };
}
