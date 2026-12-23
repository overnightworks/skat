import { bidBar, type BidBar } from "#lib/bidBar.ts";
import { EVERY_HAND_DEALT, MIDDLEHAND, table as dealtTable } from "#lib/cues.fixtures.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import type { Auction, Hand, Table } from "../routes/(start)/tables.ts";

// A table in its auction as the viewer in the middlehand's chair is told it; `viewer` seats somebody else or nobody.
export function auctionTable(
    auction: Partial<Auction>,
    hand: Partial<Hand> = {},
    viewer: number | null = MIDDLEHAND,
): Table {
    const dealt = dealtTable(1, EVERY_HAND_DEALT, { declaring: null });
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === viewer })),
        hand: { ...(dealt.hand as Hand), auction: auctionWith(auction), ...hand },
    };
}

export function seatedBar(auction: Partial<Auction>): BidBar {
    return bidBar(auctionTable(auction)) as BidBar;
}
