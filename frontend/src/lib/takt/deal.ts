import { POSITION_TOKENS } from "#lib/wire.ts";
import type { Position } from "../../routes/(start)/tables.ts";
import { flightTimeline, type CarryTracks, type HandSet, type Sides } from "./handling.ts";
import type { Place, Pose, Timeline, Track } from "./timeline.ts";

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

/** One card a deal lays down in a view: from the deck to where it rests there, showing these sides on its way. */
export interface DealtCard {
    readonly dealt: Dealt;
    readonly from: Place;
    readonly to: Place;
    /** A card the viewer holds turns its face up; every other card shows its back all the way. */
    readonly sides: Extract<Sides, "back" | "turns-up">;
}

/** A dealt card's part of the deal: its tracks run from the deal's cue, and it lies on the deck until it leaves. */
export interface DealtFlight extends Timeline<Pick<CarryTracks, "card"> & Partial<CarryTracks>> {
    /** From the cue to the instant the card leaves the deck with its packet. */
    readonly leavesAfter: number;
}

/**
 * The most parts a deal holds at once, a part that waits on the deck for its packet included. A deal moves every card
 * of the table where any other moment moves a handful, so it has a bound of its own: thirty-two cards and the backs of
 * the viewer's ten are within it, and what a deal gains besides has to fit.
 */
export const MOST_MOVING_AT_ONCE = 44;

// What the dealer deals in turn: three cards to each hand, the skat's two, four to each hand and three to each.
const PACKETS = [3, "skat", 4, 3] as const;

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

/**
 * How long a deal lasts in a set, from its cue until the last card rests. It is the set's alone: no place, no seed and
 * no view makes a deal longer, so the stage paces by it.
 */
export function dealSeconds({ deal, hand }: DealingSet): number {
    return packetLeavesAfter(deal, ROUNDS.at(-1) as Round, POSITION_TOKENS.length - 1) + hand.carrySeconds;
}

/**
 * One card of a deal: it lies on the dealer's deck until its packet leaves, then flies to where it rests as the set
 * carries a card. The cards of a packet leave together, and each flies its own bow and tilt, drawn from the game's seed
 * by the seat and the place in its fan, which every view shows alike.
 */
export function dealtTimeline(set: DealingSet, seed: string, { dealt, from, to, sides }: DealtCard): DealtFlight {
    const leaves = leavesAfter(set.deal, dealt);
    const whose = dealt.to === "skat" ? "skat" : String(dealt.seat);
    const label = `deal/${whose}/${String(dealt.index)}`;
    const { seconds, tracks } = flightTimeline(set.hand, seed, { from, to, sides, label });
    const card: Track<Pose> = (since) => tracks.card(since - leaves);
    return {
        leavesAfter: leaves,
        seconds: leaves + seconds,
        // A card that shows its back all the way has no other side to show.
        tracks: sides === "back" ? { card } : { card, rear: (since) => tracks.rear(since - leaves) },
    };
}
