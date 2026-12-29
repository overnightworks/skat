import type { Auction, Chair, Table } from "../routes/(start)/tables.ts";

// The id the page tests give their table; a table id is 32 lowercase hexadecimal characters.
export const TABLE_ID = "a".repeat(32);

// An auction that is over and tells nothing, with what a test is about.
export function auctionWith(changes: Partial<Auction> = {}): Auction {
    return {
        turn_seat: null,
        facing_seat: null,
        awaiting: null,
        standing: null,
        values: [],
        words: [],
        steps: [],
        declared: null,
        plan: null,
        bids_ahead: false,
        hand_values: [],
        ...changes,
    };
}

// A chair at which player `seat` sits, with what a test is about.
export function chairWith(seat: number, changes: Partial<Chair> = {}): Chair {
    return {
        seat,
        occupant_name: `player ${String(seat)}`,
        occupant_kind: "person",
        is_mine: false,
        is_away: false,
        ready: false,
        total: null,
        hand: null,
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
        ...changes,
    };
}

// The three chairs as the viewer at `mine` sees them (no seat is a watcher's), with the changes of each seat by number.
export function chairs(mine: number | null | undefined, changes: Record<number, Partial<Chair>> = {}): Chair[] {
    return [1, 2, 3].map((seat) => chairWith(seat, { is_mine: seat === mine, ...changes[seat] }));
}

// A table with no hand, result, series, abort, options, style, bock or end, seen by a watcher; its first series is number 1.
export function tableWith(changes: Partial<Table> = {}): Table {
    return {
        id: TABLE_ID,
        version: 1,
        chairs: chairs(undefined),
        watchers: 0,
        reactions: [],
        offers: [],
        hand: null,
        result: null,
        passed_in: null,
        series: null,
        series_number: 1,
        aborted: null,
        options: null,
        style: null,
        bock: null,
        ended: null,
        ...changes,
    };
}
