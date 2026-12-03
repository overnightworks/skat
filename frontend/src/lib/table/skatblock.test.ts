import { describe, expect, it } from "vitest";
import { DECLARED_ENTRY, RAMSCH_ENTRY } from "#lib/series.fixtures.ts";
import { words } from "#lib/words.ts";
import type { SeriesEntry } from "../../routes/(start)/seriesList.ts";
import { skatblock } from "./skatblock.ts";

const NOBODY_SEATED: ReadonlyMap<string, number> = new Map();

function declared(number: number, name: string, seat: number, score: number, changes: object = {}): SeriesEntry {
    return { ...DECLARED_ENTRY, number, declarer_name: name, declarer_seat: seat, score, ...changes };
}

function ramsch(number: number, scores: [number, number, number], changes: object = {}): SeriesEntry {
    return {
        ...RAMSCH_ENTRY,
        number,
        seats: [
            { name: "Anna", kind: "person", score: scores[0] },
            { name: "Ben", kind: "person", score: scores[1] },
            { name: "Cleo", kind: "person", score: scores[2] },
        ],
        ...changes,
    } as SeriesEntry;
}

const TOTALS = (cells: ReturnType<typeof skatblock>["rows"][number]["cells"]): (string | null)[] =>
    cells.map((cell) => cell?.total ?? null);

describe("the Skatblock", () => {
    it("lists the games in the order played, which is the order the server lists them", () => {
        const block = skatblock(
            [declared(1, "Anna", 1, 24), declared(2, "Ben", 2, 18), declared(3, "Anna", 1, 36)],
            NOBODY_SEATED,
        );

        expect(block.rows.map((row) => row.game.number)).toEqual([1, 2, 3]);
    });

    it("writes each running total in the column of the player the game counted for", () => {
        const block = skatblock(
            [declared(1, "Anna", 1, 24), declared(2, "Ben", 2, 18), declared(3, "Anna", 1, 36)],
            NOBODY_SEATED,
        );

        expect(block.columns.map((column) => column.name)).toEqual(["Anna", "Ben"]);
        expect(block.rows.map((row) => TOTALS(row.cells))).toEqual([
            ["24", null],
            [null, "18"],
            ["60", null],
        ]);
        expect(block.foot.map((cell) => cell.total)).toEqual(["60", "18"]);
    });

    it("writes a lost game's total with the minus sign and marks it negative", () => {
        const block = skatblock([declared(1, "Anna", 1, 24), declared(2, "Anna", 1, -72)], NOBODY_SEATED);

        expect(block.rows[1]?.cells[0]).toEqual({ total: "−48", negative: true });
        expect(block.foot[0]).toMatchObject({ total: "−48", negative: true });
    });

    it("gives every seated player a column from the start, left to right by seat", () => {
        const block = skatblock(
            [declared(1, "Cleo", 3, 24)],
            new Map([
                ["Anna", 1],
                ["Ben", 2],
                ["Cleo", 3],
            ]),
        );

        expect(block.columns).toEqual([
            { name: "Anna", seat: 1 },
            { name: "Ben", seat: 2 },
            { name: "Cleo", seat: 3 },
        ]);
        expect(block.rows[0]?.cells.map((cell) => cell?.total ?? null)).toEqual([null, null, "24"]);
    });

    it("keeps the column of a player who left beside whoever took their chair", () => {
        const block = skatblock(
            [declared(1, "Ben", 2, 24), declared(2, "Dora", 2, 18)],
            new Map([
                ["Anna", 1],
                ["Dora", 2],
                ["Cleo", 3],
            ]),
        );

        expect(block.columns.map((column) => column.name)).toEqual(["Anna", "Ben", "Dora", "Cleo"]);
        expect(block.foot.map((cell) => cell.total)).toEqual(["0", "24", "18", "0"]);
    });

    it("writes a Ramsch into the columns of the seats it counted for and none of the others", () => {
        const block = skatblock([declared(1, "Anna", 1, 24), ramsch(2, [0, -40, 0])], NOBODY_SEATED);

        expect(block.columns.map((column) => column.name)).toEqual(["Anna", "Ben", "Cleo"]);
        expect(TOTALS(block.rows[1]?.cells ?? [])).toEqual([null, "−40", null]);
        expect(block.foot.map((cell) => cell.total)).toEqual(["24", "−40", "0"]);
    });

    it("names a Ramsch's row by the Ramsch and carries no declared game", () => {
        const block = skatblock([ramsch(1, [0, -40, 0])], NOBODY_SEATED);

        expect(block.rows[0]?.game.game).toBeNull();
        expect(block.rows[0]?.game.name).toBe(words["table.seriesRamschOf"]({ name: "Ben" }));
    });

    it("marks a game that counted a Bock factor and no other", () => {
        const block = skatblock(
            [
                declared(1, "Anna", 1, 24),
                declared(2, "Anna", 1, 48, { bock_factor: 2 }),
                ramsch(3, [0, -80, 0], { bock_factor: 2 }),
            ],
            NOBODY_SEATED,
        );

        expect(block.rows.map((row) => row.bock)).toEqual([false, true, true]);
    });

    it("circles the leader", () => {
        const block = skatblock([declared(1, "Anna", 1, 24), declared(2, "Ben", 2, 48)], NOBODY_SEATED);

        expect(block.foot.map((cell) => cell.leads)).toEqual([false, true]);
    });

    it("circles every player who ties for the lead", () => {
        const block = skatblock(
            [declared(1, "Anna", 1, 24), declared(2, "Ben", 2, 24), declared(3, "Cleo", 3, 10)],
            NOBODY_SEATED,
        );

        expect(block.foot.map((cell) => cell.leads)).toEqual([true, true, false]);
    });

    it("circles nobody while everyone stands level", () => {
        const empty = skatblock([], new Map([["Anna", 1]]));
        const level = skatblock([ramsch(1, [0, 0, 0])], NOBODY_SEATED);

        expect(empty.foot.map((cell) => cell.leads)).toEqual([false]);
        expect(level.foot.map((cell) => cell.leads)).toEqual([false, false, false]);
    });

    it("names a player the server could not name by the word for nobody", () => {
        const block = skatblock([declared(1, "ignored", 1, 24, { declarer_name: null })], NOBODY_SEATED);

        expect(block.columns[0]?.name).toBe(words["table.seriesNameless"]);
    });
});
