import { handWaits, lockedChairs } from "#lib/openChair.ts";
import type { Table } from "../../routes/(start)/tables.ts";

/** What the viewer may do with a chair nobody sits on: take it, find it locked, return to the one she left, or, sitting herself, invite to it. */
export type FreeChair = "take" | "locked" | "return" | "invite";

/** A chair nobody sits on as the viewer meets it; none for an occupied chair. */
export function freeChairAt(table: Table, seat: number): FreeChair | null {
    const chair = table.chairs.find((candidate) => candidate.seat === seat);
    if (chair?.occupant_name !== null) return null;
    if (table.chairs.some((other) => other.is_mine)) return "invite";
    if (chair.is_mine_to_return) return "return";
    return lockedChairs(table).has(seat) ? "locked" : "take";
}

/** Whether a tap on a free chair sits at once or asks first: while a hand runs the sitter takes over the open chair's cards, which a person returning to her own chair already holds. */
export function sitStep(table: Table, seat: number): "sit" | "ask" {
    return handWaits(table.hand) && freeChairAt(table, seat) !== "return" ? "ask" : "sit";
}

/** The open chair a question before a sit is about: the hand waits and the chair the tap asked about is still free. */
export function askedChair(table: Table, asking: number | null): Table["chairs"][number] | undefined {
    if (!handWaits(table.hand)) return undefined;
    return table.chairs.find((candidate) => candidate.seat === asking && candidate.occupant_name === null);
}
