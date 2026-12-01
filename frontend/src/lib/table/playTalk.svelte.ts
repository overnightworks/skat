import { cardsToPlay } from "#lib/playView.ts";
import { words } from "#lib/words.ts";
import { includesCard, playCard, type Card, type Table } from "../../routes/(start)/tables.ts";

/** What a person has done with her hand on turn: the card a first tap lifted and the version a card was sent at. */
export const playTalk = $state<{ lifted: Card | null; sentAtVersion: number | null }>({
    lifted: null,
    sentAtVersion: null,
});

/** Where a refusal of the play is told: the table's note. */
export type Tell = (note: string) => void;

/** No lifted card and none under way, as on a table the page has just opened or left. */
export function resetPlayTalk(): void {
    playTalk.lifted = null;
    playTalk.sentAtVersion = null;
}

/** A card is under way from the tap until the stream brings a new version; only a refusal ends it sooner. */
export function cardIsUnderWay(table: Table): boolean {
    return playTalk.sentAtVersion === table.version;
}

/** A lifted card belongs to the viewer's turn and does not outlive it, as a reload does not either. */
export function settleLift(table: Table): void {
    if (cardsToPlay(table) === null) playTalk.lifted = null;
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
