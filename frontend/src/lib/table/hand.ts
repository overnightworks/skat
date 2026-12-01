import { cardsToPlay } from "#lib/playView.ts";
import { words } from "#lib/words.ts";
import { cardName, gameWord, includesCard, type Card, type Table } from "../../routes/(start)/tables.ts";
import { gamePlayed, inHandOrder, isTrump, playingSuit } from "./trumps.ts";

/** One card of the own hand with what a look draws of it. */
export interface HandCard {
    readonly card: Card;
    /** The card's accessible name. */
    readonly name: string;
    readonly trump: boolean;
    /** It is the viewer's turn and the rules let this card go. */
    readonly playable: boolean;
    /** The viewer tapped it once; a second tap plays it. */
    readonly lifted: boolean;
}

/** The viewer's own hand in the game's order. */
export interface HandScene {
    /** The hand's accessible name. */
    readonly name: string;
    readonly cards: readonly HandCard[];
}

/** The viewer's own cards, or none for a watcher and between hands; `lifted` is the card a first tap raised. */
export function handScene(table: Table, lifted: Card | null): HandScene | null {
    const own = table.hand?.own_cards ?? [];
    if (own.length === 0) return null;
    const game = gamePlayed(table);
    const legal = cardsToPlay(table) ?? [];
    return {
        name: words["play.handName"],
        cards: inHandOrder(own, game).map((card) => ({
            card,
            name: cardName(card),
            trump: isTrump(card, game),
            playable: includesCard(legal, card),
            lifted: lifted !== null && includesCard([lifted], card),
        })),
    };
}

/** What the card led asks the viewer, who is on turn, to follow: its playing suit as a sentence; none without a lead. */
export function followLine(table: Table): string | null {
    const led = table.hand?.playing?.current_trick[0];
    if (led === undefined || cardsToPlay(table) === null) return null;
    const suit = playingSuit(led.card, gamePlayed(table));
    return suit === "trump" ? words["play.followTrump"] : words["play.followSuit"]({ suit: gameWord(suit) });
}
