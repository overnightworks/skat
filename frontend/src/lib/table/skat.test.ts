import { describe, expect, it } from "vitest";
import { declaringAt, playing, table } from "#lib/cues.fixtures.ts";
import type { Hand, Table } from "../../routes/(start)/tables.ts";
import { words } from "#lib/words.ts";
import { skatScene } from "./skat.ts";

function withHand(source: Table, changes: Partial<Hand>): Table {
    return { ...source, hand: { ...(source.hand as Hand), ...changes } };
}

const IN_THE_AUCTION = table(1, [10, 10, 10], { declaring: null });

describe("skatScene", () => {
    it("counts the skat the server says lies there while the auction runs", () => {
        expect(skatScene(IN_THE_AUCTION)?.count).toBe(2);
        expect(skatScene(withHand(IN_THE_AUCTION, { skat_count: 1 }))?.count).toBe(1);
    });

    it("is named for a screen reader with the cards that lie there", () => {
        expect(skatScene(IN_THE_AUCTION)?.name).toBe(`${words["table.sheetSkat"]}, ${words["table.chairCards"](2)}`);
    });

    it("counts none between hands", () => {
        expect(skatScene({ ...IN_THE_AUCTION, hand: null })).toBeNull();
    });

    it("counts none once the skat is taken", () => {
        expect(skatScene(withHand(IN_THE_AUCTION, { skat_count: 0 }))).toBeNull();
    });

    it("counts none once a game is played, whatever the server still counts", () => {
        const played = table(1, [10, 10, 10], { declaring: declaringAt("declared"), current: [] });

        expect(skatScene(withHand(played, { skat_count: 2 }))).toBeNull();
    });

    it("counts none once a Ramsch is played", () => {
        const ramsch = withHand(IN_THE_AUCTION, { ramsch: true, skat_count: 2, playing: playing({ turn_seat: 1 }) });

        expect(skatScene(ramsch)).toBeNull();
    });

    it("counts the skat of a Ramsch that is still pushed", () => {
        expect(skatScene(withHand(IN_THE_AUCTION, { ramsch: true, playing: null }))?.count).toBe(2);
    });
});
