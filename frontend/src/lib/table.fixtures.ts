import type { Auction, Table } from "../routes/(start)/tables.ts";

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

// What a table answers while it has no result, series, abort, options, style, bock or end; the first series is number 1.
export const BARE_TABLE_FIELDS = {
    result: null,
    passed_in: null,
    series: null,
    series_number: 1,
    aborted: null,
    options: null,
    style: null,
    bock: null,
    ended: null,
    offers: [],
} satisfies Partial<Table>;
