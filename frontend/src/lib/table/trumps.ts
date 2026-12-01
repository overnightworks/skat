import { RAMSCH_PLAYS_AS, RANKS_OUTSIDE_TRUMP, SUIT_TOKENS, TRUMPS } from "#lib/wire.ts";
import type { Card, Game, Rank, Suit, Table } from "../../routes/(start)/tables.ts";

/** What a card counts as in play: its suit, or trump. */
export type PlayingSuit = Suit | "trump";

// Before a game is known a hand is laid out as Grand lays it, jacks first, which carries no rule of play.
const GAME_BEFORE_ONE_IS_KNOWN: Game = "grand";

function trumpPlace(card: Card, game: Game): number {
    return TRUMPS[game].findIndex(([suit, rank]) => suit === card.suit && rank === card.rank);
}

/** The game whose trumps and ranks the hand follows: the declared game, a Ramsch's own, or none before the declaring. */
export function gamePlayed(table: Table): Game | null {
    const hand = table.hand;
    return hand?.declaring?.declaration?.game ?? (hand?.ramsch === true ? RAMSCH_PLAYS_AS : null);
}

/** Whether `card` is trump in `game`; no card is before a game is known. */
export function isTrump(card: Card, game: Game | null): boolean {
    return game !== null && trumpPlace(card, game) >= 0;
}

/** The suit `card` counts as in `game`, which a card led asks the next player to follow. */
export function playingSuit(card: Card, game: Game | null): PlayingSuit {
    return isTrump(card, game) ? "trump" : card.suit;
}

// The suits that are no trump, in the order a hand shows them.
function sideSuits(game: Game): readonly Suit[] {
    return SUIT_TOKENS.filter((suit) => suit !== game);
}

function handPlace(card: Card, game: Game): number {
    const trumps = TRUMPS[game];
    const place = trumpPlace(card, game);
    if (place >= 0) return place;
    const ranks: readonly Rank[] = RANKS_OUTSIDE_TRUMP[game];
    return trumps.length + sideSuits(game).indexOf(card.suit) * ranks.length + ranks.indexOf(card.rank);
}

/** The cards in the order a hand shows them: the trumps highest first, then each other suit by its ranks. */
export function inHandOrder(cards: readonly Card[], game: Game | null): Card[] {
    const shown = game ?? GAME_BEFORE_ONE_IS_KNOWN;
    return [...cards].sort((first, second) => handPlace(first, shown) - handPlace(second, shown));
}
