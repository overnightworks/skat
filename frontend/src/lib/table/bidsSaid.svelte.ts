import type { BidSaid, Cue } from "#lib/cues.ts";
import type { Table } from "../../routes/(start)/tables.ts";
// The bids of the latest update that brought any, whose bubbles spring up; a table shown as it stands has none.
let said = $state<BidSaid[]>([]);

/** The bids this page saw said in its latest update that brought any. */
export function bidsSaid(): readonly BidSaid[] {
    return said;
}

/** Takes in the cues of a streamed table: the bids they bring replace the last; the first table brings none. */
export function tellBidsSaid(previous: Table | undefined, cues: readonly Cue[]): void {
    const brought = cues.filter((cue): cue is Cue & { kind: "bid-said" } => cue.kind === "bid-said");
    if (previous === undefined || brought.length > 0) said = brought;
}

/** No bid is said, as on a table the page has just opened or left. */
export function resetBidsSaid(): void {
    said = [];
}
