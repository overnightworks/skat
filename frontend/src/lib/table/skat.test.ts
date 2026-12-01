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
    it.each([
        ["two while the auction runs", IN_THE_AUCTION, 2],
        ["one when the server counts one", withHand(IN_THE_AUCTION, { skat_count: 1 }), 1],
    ])("counts the skat the server says lies there: %s", (_name, source, count) => {
        expect(skatScene(source)?.count).toBe(count);
    });

    it("is named for a screen reader with the cards that lie there", () => {
        expect(skatScene(IN_THE_AUCTION)?.name).toBe(`${words["table.sheetSkat"]}, ${words["table.chairCards"](2)}`);
    });

    it.each([
        ["between hands", { ...IN_THE_AUCTION, hand: null }],
        ["once the skat is taken", withHand(IN_THE_AUCTION, { skat_count: 0 })],
        [
            "once a game is played, whatever the server still counts",
            withHand(table(1, [10, 10, 10], { declaring: declaringAt("declared"), current: [] }), { skat_count: 2 }),
        ],
        [
            "once a Ramsch is played",
            withHand(IN_THE_AUCTION, { ramsch: true, skat_count: 2, playing: playing({ turn_seat: 1 }) }),
        ],
    ])("counts none %s", (_name, source) => {
        expect(skatScene(source)).toBeNull();
    });

    it("counts the skat of a Ramsch that is still pushed", () => {
        expect(skatScene(withHand(IN_THE_AUCTION, { ramsch: true, playing: null }))?.count).toBe(2);
    });
});
