import { cardsToPlay, playingOf } from "#lib/playView.ts";
import { words } from "#lib/words.ts";
import { includesCard, playCard, type Card, type Table } from "../../routes/(start)/tables.ts";
import { followLine, handHeld } from "./hand.ts";

/**
 * What a person has done with her hand: the card a first tap lifted on turn, the card she chose ahead off turn, and the
 * version a card was sent at.
 */
export const playTalk = $state<{ lifted: Card | null; ahead: Card | null; sentAtVersion: number | null }>({
    lifted: null,
    ahead: null,
    sentAtVersion: null,
});

/** Where a refusal of the play is told: the table's note. */
export type Tell = (note: string) => void;

/** No lifted or chosen card and none under way, as on a table the page has just opened or left. */
export function resetPlayTalk(): void {
    playTalk.lifted = null;
    playTalk.ahead = null;
    playTalk.sentAtVersion = null;
}

/** A card is under way from the tap until the stream brings a new version; only a refusal ends it sooner. */
export function cardIsUnderWay(table: Table): boolean {
    return playTalk.sentAtVersion === table.version;
}

/**
 * A lifted card belongs to the viewer's turn and does not outlive it; a card chosen ahead belongs to the viewer's hand in
 * play and does not outlive it. A reload forgets both.
 */
export function settleLift(table: Table): void {
    if (cardsToPlay(table) === null) playTalk.lifted = null;
    const held = table.hand?.own_cards ?? [];
    if (playTalk.ahead !== null && (playingOf(table) === null || !includesCard(held, playTalk.ahead))) {
        playTalk.ahead = null;
    }
}

/** Sends the card and tells a refusal; true when the table took it. */
export async function sendCard(id: string, table: Table, card: Card, tell: Tell): Promise<boolean> {
    tell("");
    playTalk.sentAtVersion = table.version;
    const answer = await playCard(id, table.version, crypto.randomUUID(), card);
    if (answer.kind !== "table") {
        playTalk.sentAtVersion = null;
        tell(words["play.commandFailed"]);
    }
    return answer.kind === "table";
}

/** A tap on a playable card: the first lifts it, a tap on another moves the lift, and the second plays it. */
export function tapCard(id: string, table: Table, card: Card, tell: Tell): void {
    if (playTalk.lifted !== null && includesCard([playTalk.lifted], card)) void sendCard(id, table, card, tell);
    else playTalk.lifted = card;
}

/** A tap on a card off turn: the first chooses it, a tap on another moves the choice, and a second tap takes it back. */
export function markAhead(card: Card): void {
    playTalk.ahead = playTalk.ahead !== null && includesCard([playTalk.ahead], card) ? null : card;
}

/**
 * Plays the card chosen ahead once the viewer's turn stands on this page: the table offers cards, no trick moves, no
 * request or wait holds the hand and no card is under way. The choice is cleared as it is sent, so it falls once; a card
 * the table does not offer is dropped and the note says what to follow.
 */
export function fallAhead(id: string, table: Table, moving: boolean, tell: Tell): void {
    const offered = cardsToPlay(table);
    const card = playTalk.ahead;
    if (card === null || offered === null || moving || handHeld(table) || cardIsUnderWay(table)) return;
    playTalk.ahead = null;
    if (includesCard(offered, card)) void sendCard(id, table, card, tell);
    // Without a lead every card is offered, so a card that is not offered means a lead stands and followLine is set.
    else tell(words["play.aheadNotAllowed"]({ reason: followLine(table) as string }));
}
