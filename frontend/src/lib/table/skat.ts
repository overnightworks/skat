import { gameInPlay } from "#lib/playView.ts";
import { ramschTrick } from "#lib/ramschView.ts";
import { words } from "#lib/words.ts";
import type { Table } from "../../routes/(start)/tables.ts";

/** The skat lying face down on the felt. */
export interface SkatScene {
    readonly count: number;
    /** What the skat is called to a screen reader, with how many cards lie there. */
    readonly name: string;
}

/** The skat of the running hand, until a trick is played; none between hands and once it is taken. */
export function skatScene(table: Table): SkatScene | null {
    if (table.hand === null) return null;
    const trick = gameInPlay(table)?.playing ?? ramschTrick(table);
    const count = trick === null ? table.hand.skat_count : 0;
    return count === 0 ? null : { count, name: `${words["table.sheetSkat"]}, ${words["table.chairCards"](count)}` };
}
