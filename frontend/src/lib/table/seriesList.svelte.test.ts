// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ramschResult, table as withResult } from "#lib/result.fixtures.ts";
import { DECLARED_ENTRY, GIVEN_UP_SHEET, RAMSCH_ENTRY, seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import { TABLE_LIST_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import type { SeriesEntry } from "../../routes/(start)/seriesList.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import {
    back,
    closeList,
    openedSheet,
    openGame,
    openList,
    readClosedList,
    readOpenedSheet,
    readResultCourse,
    rereadWhileOpen,
    resultCourse,
    seriesList,
    settleList,
} from "./seriesList.svelte.ts";

const ID = "a".repeat(32);
const LIST_PATH = `${TABLES_PATH}/${ID}${TABLE_LIST_SUFFIX}`;
const FIRST: SeriesEntry = { ...DECLARED_ENTRY, number: 1 };
const SECOND: SeriesEntry = { ...RAMSCH_ENTRY, number: 2 };

let listed: SeriesEntry[] | null;
let sheetFailed: boolean;

function reads(path: string): number {
    return vi.mocked(fetch).mock.calls.filter(([each]) => each === path).length;
}

function answer(path: string): Response {
    if (path === LIST_PATH)
        return listed === null ? new Response(null, { status: 500 }) : Response.json({ entries: listed });
    return sheetFailed ? new Response(null, { status: 500 }) : Response.json(GIVEN_UP_SHEET);
}

/** Holds every read of `path` until the test answers it, in the order the page started them. */
function holdReads(path: string): (() => void)[] {
    const answers: (() => void)[] = [];
    vi.stubGlobal(
        "fetch",
        vi.fn((requested: string) =>
            requested === path
                ? new Promise<Response>((resolve) => {
                      answers.push(() => {
                          resolve(answer(requested));
                      });
                  })
                : Promise.resolve(answer(requested)),
        ),
    );
    return answers;
}

function settled(): Promise<void> {
    return new Promise((resolve) => {
        setTimeout(resolve, 0);
    });
}

describe("the series' list", () => {
    let table = $state.raw({ id: ID, version: 1 });
    let stop: () => void;

    beforeEach(() => {
        listed = [FIRST];
        sheetFailed = false;
        vi.stubGlobal(
            "fetch",
            vi.fn((path: string) => Promise.resolve(answer(path))),
        );
        table = { id: ID, version: 1 };
        stop = $effect.root(() => {
            const id = $derived(table.id);
            $effect(() => rereadWhileOpen(table));
            $effect(() => readOpenedSheet(id));
        });
        flushSync();
    });

    afterEach(() => {
        stop();
        closeList();
        vi.unstubAllGlobals();
    });

    it("reads nothing while it is closed", () => {
        table = { id: ID, version: 2 };
        flushSync();

        expect(reads(LIST_PATH)).toBe(0);
    });

    it("opens with the games the server lists", async () => {
        openList();
        flushSync();

        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });
        expect(seriesList.failed).toBe(false);
    });

    it("reads again whenever the table moves on while it is open", async () => {
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });

        listed = [FIRST, SECOND];
        table = { id: ID, version: 2 };
        flushSync();

        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST, SECOND]);
        });
    });

    it("says a read failed and keeps the games it already shows", async () => {
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });

        listed = null;
        table = { id: ID, version: 2 };
        flushSync();

        await vi.waitFor(() => {
            expect(seriesList.failed).toBe(true);
        });
        expect(seriesList.entries).toEqual([FIRST]);
    });

    it("opens empty again after it was closed with games in it", async () => {
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });
        closeList();

        openList();

        expect(seriesList.entries).toBeNull();
        expect(seriesList.opened).toBeNull();
    });

    it("opens a game's sheet and goes back to the list", async () => {
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });

        openGame(FIRST.number);
        flushSync();
        await vi.waitFor(() => {
            expect(openedSheet.view).not.toBeNull();
        });
        back();

        expect(seriesList.opened).toBeNull();
        expect(seriesList.open).toBe(true);
    });

    it("reads the opened game's sheet once, however often the list is read again", async () => {
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });
        openGame(FIRST.number);
        flushSync();
        await vi.waitFor(() => {
            expect(openedSheet.view).not.toBeNull();
        });

        table = { id: ID, version: 2 };
        flushSync();
        await vi.waitFor(() => {
            expect(reads(LIST_PATH)).toBe(2);
        });

        expect(reads(`${LIST_PATH}/${String(FIRST.number)}`)).toBe(1);
    });

    it("says the sheet could not be read", async () => {
        sheetFailed = true;
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });

        openGame(FIRST.number);
        flushSync();

        await vi.waitFor(() => {
            expect(openedSheet.failed).toBe(true);
        });
        expect(openedSheet.view).toBeNull();
    });

    it("drops a list read that answers after a newer one", async () => {
        const answers = holdReads(LIST_PATH);
        openList();
        flushSync();
        listed = [FIRST, SECOND];
        table = { id: ID, version: 2 };
        flushSync();
        answers[1]?.();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST, SECOND]);
        });

        listed = null;
        answers[0]?.();
        await settled();

        expect(seriesList.failed).toBe(false);
        expect(seriesList.entries).toEqual([FIRST, SECOND]);
    });

    it("drops a sheet that answers after the way back", async () => {
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST]);
        });
        const answers = holdReads(`${LIST_PATH}/${String(FIRST.number)}`);
        openGame(FIRST.number);
        flushSync();
        back();
        flushSync();

        answers[0]?.();
        await settled();

        expect(openedSheet.view).toBeNull();
    });

    it("opens the sheet of a game nobody declared", async () => {
        listed = [FIRST, SECOND];
        openList();
        flushSync();
        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST, SECOND]);
        });

        openGame(SECOND.number);
        flushSync();

        await vi.waitFor(() => {
            expect(openedSheet.view).not.toBeNull();
        });
    });

    it("closes once the table shows no count, and stays open while it does", () => {
        openList();
        settleList(tableBetweenGames(0, seriesAt({ game_number: 2 })));
        expect(seriesList.open).toBe(true);

        settleList(tableBetweenGames(0, seriesAt({ game_number: 3, over: true })));

        expect(seriesList.open).toBe(false);
    });
});

describe("the games of an ended table", () => {
    afterEach(() => {
        closeList();
        vi.unstubAllGlobals();
    });

    it("reads the games once and holds the list open while the page shows the table", async () => {
        listed = [FIRST, SECOND];
        sheetFailed = false;
        vi.stubGlobal(
            "fetch",
            vi.fn((path: string) => Promise.resolve(answer(path))),
        );

        const stop = readClosedList(ID);

        await vi.waitFor(() => {
            expect(seriesList.entries).toEqual([FIRST, SECOND]);
        });
        expect([seriesList.open, seriesList.failed, reads(LIST_PATH)]).toEqual([true, false, 1]);
        stop();
        expect(seriesList.open).toBe(false);
    });

    it("says a read failed and shows no games", async () => {
        listed = null;
        vi.stubGlobal(
            "fetch",
            vi.fn((path: string) => Promise.resolve(answer(path))),
        );

        const stop = readClosedList(ID);

        await vi.waitFor(() => {
            expect(seriesList.failed).toBe(true);
        });
        expect(seriesList.entries).toBeNull();
        stop();
    });

    it("drops a read that answers after the page left the table", async () => {
        listed = [FIRST];
        const answers = holdReads(LIST_PATH);

        readClosedList(ID)();
        answers[0]?.();
        await settled();

        expect(seriesList.entries).toBeNull();
    });
});

describe("the result's course", () => {
    const GAME_PATH = (number: number): string => `${LIST_PATH}/${String(number)}`;
    const resultAt = (number: number | null, version = 1): Table => ({
        ...withResult(1, {}),
        version,
        series: number === null ? null : seriesAt({ game_number: number }),
    });
    let shown = $state.raw<Table | null>(null);
    let stop: () => void;

    beforeEach(() => {
        listed = [FIRST];
        sheetFailed = false;
        vi.stubGlobal(
            "fetch",
            vi.fn((path: string) => Promise.resolve(answer(path))),
        );
        shown = null;
        stop = $effect.root(() => {
            readResultCourse(() => shown);
        });
        flushSync();
    });

    afterEach(() => {
        stop();
        vi.unstubAllGlobals();
    });

    it("reads the sheet by the list's number of the game, not by the deals made, which count a passed-in hand", async () => {
        shown = resultAt(4);
        flushSync();

        await vi.waitFor(() => {
            expect(resultCourse.view).not.toBeNull();
        });
        expect(reads(GAME_PATH(1))).toBe(1);
        expect(reads(GAME_PATH(4))).toBe(0);
    });

    it("reads the sheet of a Ramsch result, which declares no game", async () => {
        listed = [{ ...RAMSCH_ENTRY, number: 1 }];
        shown = { ...resultAt(4), result: ramschResult([0, 0, 0], [0, 0, 0], {}) };
        flushSync();

        await vi.waitFor(() => {
            expect(resultCourse.view).not.toBeNull();
        });
        expect(reads(GAME_PATH(1))).toBe(1);
    });

    it.each([
        ["no table", null],
        ["no result", { ...resultAt(4), result: null }],
        ["no series", resultAt(null)],
    ])("reads nothing with %s", async (_name, table) => {
        shown = table;
        flushSync();
        await settled();

        expect(vi.mocked(fetch)).not.toHaveBeenCalled();
    });

    it("reads once for the game, however many newer tables it shows", async () => {
        shown = resultAt(4);
        flushSync();
        await vi.waitFor(() => {
            expect(resultCourse.view).not.toBeNull();
        });

        shown = resultAt(4, 2);
        flushSync();
        await settled();

        expect(reads(GAME_PATH(1))).toBe(1);
        expect(resultCourse.view).not.toBeNull();
    });

    it("reads again for the next game and shows none of the last one meanwhile", async () => {
        shown = resultAt(4);
        flushSync();
        await vi.waitFor(() => {
            expect(resultCourse.view).not.toBeNull();
        });
        listed = [FIRST, SECOND];
        const answers = holdReads(GAME_PATH(2));

        shown = { ...resultAt(4, 2), result: null };
        flushSync();
        shown = resultAt(5, 3);
        flushSync();

        expect(resultCourse.view).toBeNull();
        await vi.waitFor(() => {
            expect(answers).toHaveLength(1);
        });
        answers[0]?.();
        await vi.waitFor(() => {
            expect(resultCourse.view).not.toBeNull();
        });
        expect(reads(GAME_PATH(2))).toBe(1);
    });

    it("drops a sheet that arrives after the result left", async () => {
        const answers = holdReads(GAME_PATH(1));
        shown = resultAt(4);
        flushSync();
        await vi.waitFor(() => {
            expect(answers).toHaveLength(1);
        });
        shown = { ...resultAt(4, 2), result: null };
        flushSync();

        answers[0]?.();
        await settled();

        expect(resultCourse.view).toBeNull();
    });

    it("reads no sheet when the result left before the list arrived", async () => {
        const answers = holdReads(LIST_PATH);
        shown = resultAt(4);
        flushSync();
        await vi.waitFor(() => {
            expect(answers).toHaveLength(1);
        });
        shown = { ...resultAt(4, 2), result: null };
        flushSync();

        answers[0]?.();
        await settled();

        expect(reads(GAME_PATH(1))).toBe(0);
        expect(resultCourse.view).toBeNull();
        expect(resultCourse.failed).toBe(false);
    });

    it("says the course failed when the list cannot be read", async () => {
        listed = null;
        shown = resultAt(4);
        flushSync();

        await vi.waitFor(() => {
            expect(resultCourse.failed).toBe(true);
        });
        expect(resultCourse.view).toBeNull();
    });

    it("says a sheet that could not be read", async () => {
        sheetFailed = true;
        shown = resultAt(4);
        flushSync();

        await vi.waitFor(() => {
            expect(resultCourse.failed).toBe(true);
        });
        expect(resultCourse.view).toBeNull();
    });
});
