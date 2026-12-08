import { declinableWord, keyWord, wordLabel } from "#lib/kontra.ts";
import { cardsToPlay, playingOf } from "#lib/playView.ts";
import { mayPick, pushStage } from "#lib/pushView.ts";
import { words } from "#lib/words.ts";
import {
    cardName,
    declarerStage,
    gameWord,
    includesCard,
    type Card,
    type Table,
    type Word,
} from "../../routes/(start)/tables.ts";
import { NOTHING_DECLARED, type DeclareTalk } from "./declaring.ts";
import { cardsHeld } from "./request.ts";
import { gamePlayed, inHandOrder, isTrump, playingSuit } from "./trumps.ts";

/** One card of the own hand with what a look draws of it. */
export interface HandCard {
    readonly card: Card;
    /** The card's accessible name, which says of a card from the skat that it is one. */
    readonly name: string;
    readonly trump: boolean;
    /** It is the viewer's turn and the rules let this card go. */
    readonly playable: boolean;
    /** The viewer tapped it once; a second tap plays it. */
    readonly lifted: boolean;
    /** The viewer chose it ahead of her turn; it falls once she is on turn and the rules let it go. */
    readonly ahead: boolean;
    /** The declarer or the Ramsch's seat picked it for the skat; none while neither picks. */
    readonly picked: boolean | null;
    /** The rules let it go back as the skat; false for a card a Ramsch's put-back keeps in the hand. */
    readonly mayPick: boolean;
    /** The viewer took it from the skat and has yet to put two cards back. */
    readonly fromSkat: boolean;
}

/** The words the viewer may say now: the key's label, and while the first card waits on her, the label that gives it up. */
export interface KontraKeys {
    /** The word the key says, for the look's colour. */
    readonly kind: Word;
    /** The key's label. */
    readonly word: string;
    /** The label that gives the word up before the first card; none while the first card does not wait on the viewer. */
    readonly decline: string | null;
    /** A step sent from this version is under way, so no key takes a tap. */
    readonly busy: boolean;
}

/** The viewer's own hand in the game's order. */
export interface HandScene {
    /** The hand's accessible name. */
    readonly name: string;
    readonly cards: readonly HandCard[];
    /** The words the viewer may say now; none while the table offers her none, so a key never stands greyed. */
    readonly kontra: KontraKeys | null;
    /** The cards cannot be played while a request or the first card's wait holds them. */
    readonly held: boolean;
    /** The declarer or a Ramsch's seat picks two cards for the skat, so every card is a toggle key; none while neither does. */
    readonly picking: { readonly disabled: boolean } | null;
    /** A hand is in play and it is not her turn, so every card is a toggle key that chooses it ahead. */
    readonly marking: boolean;
    /** What the play row says while a card is chosen ahead; none while none is. */
    readonly aheadLine: string | null;
}

function mineSeat(table: Table): number | undefined {
    return table.chairs.find((chair) => chair.is_mine)?.seat;
}

/** The cards cannot be played while a request or the first card's wait holds them. */
export function handHeld(table: Table): boolean {
    return cardsHeld(table, mineSeat(table));
}

function kontraKeys(table: Table, sentFrom: number | null): KontraKeys | null {
    const word = keyWord(table);
    if (word === null) return null;
    const declinable = declinableWord(table);
    return {
        kind: word,
        word: wordLabel(word),
        decline: declinable === null ? null : words["kontra.decline"]({ word: wordLabel(declinable) }),
        busy: sentFrom === table.version,
    };
}

/**
 * The viewer's own cards, or none for a watcher and between hands; `lifted` is the card a first tap raised,
 * `sentFrom` the version a step was sent from, `declaring` what the declarer chose: the game her hand sorts to
 * until the game is declared, and the cards she picked, and `ahead` the card she chose before her turn.
 */
export function handScene(
    table: Table,
    lifted: Card | null,
    sentFrom: number | null = null,
    declaring: Pick<DeclareTalk, "game" | "picked"> = NOTHING_DECLARED,
    ahead: Card | null = null,
): HandScene | null {
    const own = table.hand?.own_cards ?? [];
    if (own.length === 0) return null;
    const taken = table.hand?.from_skat ?? [];
    const game = declaring.game ?? gamePlayed(table);
    const legal = cardsToPlay(table) ?? [];
    const pushPicking = pushStage(table) === "discarding";
    const picking = pushPicking || declarerStage(table) === "discarding";
    const allowed = pushPicking ? table.hand?.pushing?.put_back_cards : undefined;
    const marking = isMarking(table);
    return {
        name: words["play.handName"],
        cards: inHandOrder(own, game).map((card) => {
            const fromSkat = includesCard(taken, card);
            return {
                card,
                name: nameInHand(card, fromSkat),
                trump: isTrump(card, game),
                playable: includesCard(legal, card),
                lifted: isCard(lifted, card),
                ahead: isCard(ahead, card),
                picked: picking ? includesCard(declaring.picked, card) : null,
                mayPick: mayPick({ allowed }, card),
                fromSkat,
            };
        }),
        kontra: kontraKeys(table, sentFrom),
        held: handHeld(table),
        picking: picking ? { disabled: sentFrom === table.version } : null,
        marking,
        aheadLine: marking && ahead !== null ? words["play.aheadLine"] : null,
    };
}

/** Whether the turn lies with another seat, so a card chosen now is chosen ahead. */
function isMarking(table: Table): boolean {
    const turnSeat = playingOf(table)?.turn_seat;
    return turnSeat !== undefined && turnSeat !== mineSeat(table);
}

function nameInHand(card: Card, fromSkat: boolean): string {
    const name = cardName(card);
    return fromSkat ? words["play.fromSkat"]({ card: name }) : name;
}

function isCard(chosen: Card | null, card: Card): boolean {
    return chosen !== null && includesCard([chosen], card);
}

/** What the card led asks the viewer, who is on turn, to follow: its playing suit as a sentence; none without a lead. */
export function followLine(table: Table): string | null {
    const led = table.hand?.playing?.current_trick[0];
    if (led === undefined || cardsToPlay(table) === null) return null;
    const suit = playingSuit(led.card, gamePlayed(table));
    return suit === "trump" ? words["play.followTrump"] : words["play.followSuit"]({ suit: gameWord(suit) });
}
