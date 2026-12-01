import { afterEach, describe, expect, it } from "vitest";
import { table } from "#lib/cues.fixtures.ts";
import type { Cue } from "#lib/cues.ts";
import { bidsSaid, resetBidsSaid, tellBidsSaid } from "./bidsSaid.svelte.ts";

const TABLE = table(1, [10, 10, 10]);
const BID_18: Cue = { kind: "bid-said", seat: 2, word: { action: "bid", value: 18 } };
const BID_20: Cue = { kind: "bid-said", seat: 1, word: { action: "bid", value: 20 } };
const NUDGE: Cue = { kind: "nudged", seat: 1, pick: 0 };

afterEach(resetBidsSaid);

describe("the bids this page saw said", () => {
    it("are those of the latest update that brought any", () => {
        tellBidsSaid(TABLE, [BID_18]);
        tellBidsSaid(TABLE, [NUDGE, BID_20]);

        expect(bidsSaid()).toEqual([BID_20]);
    });

    it("stay through an update that brought none", () => {
        tellBidsSaid(TABLE, [BID_18]);

        tellBidsSaid(TABLE, [NUDGE]);

        expect(bidsSaid()).toEqual([BID_18]);
    });

    it("are none for the first table, which is shown as it stands", () => {
        tellBidsSaid(TABLE, [BID_18]);

        tellBidsSaid(undefined, []);

        expect(bidsSaid()).toEqual([]);
    });

    it("are none after a reset", () => {
        tellBidsSaid(TABLE, [BID_18]);

        resetBidsSaid();

        expect(bidsSaid()).toEqual([]);
    });
});
