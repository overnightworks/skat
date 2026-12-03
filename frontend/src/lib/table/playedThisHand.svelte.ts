import type { Cue } from "#lib/cues.ts";
import type { Card, Table } from "../../routes/(start)/tables.ts";

// The cards this page saw laid in the running hand; a card that was not seen laid, a reload's for one, is not among them.
let played = $state<Card[]>([]);

/** The cards this page saw played in the running hand. */
export function playedThisHand(): Card[] {
    return played;
}

/** Takes in the cues of a streamed table: the first table and a deal forget the cards, and each card played joins them. */
export function tellPlayedThisHand(previous: Table | undefined, cues: readonly Cue[]): void {
    if (previous === undefined || cues.some((cue) => cue.kind === "dealt")) played = [];
    for (const cue of cues) if (cue.kind === "card-played") played = [...played, cue.card];
}

/** No card was seen played, as on a table the page has just opened or left. */
export function resetPlayedThisHand(): void {
    played = [];
}
