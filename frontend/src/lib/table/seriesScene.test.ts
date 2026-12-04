import { describe, expect, it } from "vitest";
import { DECLARED_ENTRY, GIVEN_UP_SHEET, RAMSCH_ENTRY, seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import { gameSheetView } from "#lib/gameSheet.ts";
import { words } from "#lib/words.ts";
import type { Options, Table } from "../../routes/(start)/tables.ts";
import { closedGamesScene, gameCourse, NOTHING_SERIES_TALK, seriesScene, type SeriesTalk } from "./seriesScene.ts";

const WATCHER = 0;
const WITH_BOCK: Options = {
    show_running_points: false,
    kontra: null,
    bock: { triggers: ["passed-in"], overlap: "append" },
    ramsch: null,
    give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
};

function atGame(game: number, changes: Partial<Table> = {}): Table {
    return { ...tableBetweenGames(WATCHER, seriesAt({ game_number: game, game_count: 5 })), ...changes };
}

function talking(changes: Partial<SeriesTalk["list"]>, sheet: Partial<SeriesTalk["sheet"]> = {}): SeriesTalk {
    return {
        list: { ...NOTHING_SERIES_TALK.list, open: true, ...changes },
        sheet: { ...NOTHING_SERIES_TALK.sheet, ...sheet },
    };
}

describe("the series for a look", () => {
    it("names the count and the list key before the list is opened", () => {
        const scene = seriesScene(atGame(3), NOTHING_SERIES_TALK);

        expect(scene).toMatchObject({
            count: words["table.seriesCount"]({ game: "3", count: 5 }),
            name: words["table.seriesList"],
            panel: null,
            said: null,
        });
    });

    it.each([
        ["before the first deal", atGame(0)],
        ["once the series is over", { ...atGame(5), series: seriesAt({ game_number: 5, game_count: 5, over: true }) }],
        ["at a table without a series", tableBetweenGames(WATCHER, null)],
    ])("has no count %s", (_when, table) => {
        expect(seriesScene(table, NOTHING_SERIES_TALK)).toBeNull();
    });

    describe("the Bock chip", () => {
        it("counts the games still to come of a pending round", () => {
            const table = atGame(2, { options: WITH_BOCK, bock: { games_left: 3, factor: 2 } });

            expect(seriesScene(table, NOTHING_SERIES_TALK)?.bock).toEqual({
                word: words["rules.chipBock"],
                number: "3",
                label: words["rules.bockLeft"]({ count: 3 }),
            });
        });

        it.each([
            ["a table with Bock and no round pending", atGame(2, { options: WITH_BOCK, bock: null })],
            [
                "a table with a round that has no game left",
                atGame(2, { options: WITH_BOCK, bock: { games_left: 0, factor: 1 } }),
            ],
            ["a table without Bock", atGame(2, { options: { ...WITH_BOCK, bock: null } })],
            ["a table whose rules are not known", atGame(2)],
        ])("stands for %s nowhere", (_name, table) => {
            expect(seriesScene(table, NOTHING_SERIES_TALK)?.bock).toBeNull();
        });
    });

    describe("the panel", () => {
        it("is the block without a title or games while they load", () => {
            const loading = seriesScene(atGame(1), talking({}))?.panel;

            expect(loading).toMatchObject({ kind: "block", title: null, block: null, note: null, failed: false });
        });

        it("says that no game was played yet", () => {
            const panel = seriesScene(atGame(1), talking({ entries: [] }))?.panel;

            expect(panel).toMatchObject({ kind: "block", note: words["table.seriesListEmpty"], failed: false });
        });

        it("writes the games into the block and counts them in the title", () => {
            const entries = [
                { ...DECLARED_ENTRY, number: 1 },
                { ...RAMSCH_ENTRY, number: 2 },
            ];
            const panel = seriesScene(atGame(3), talking({ entries }))?.panel;

            expect(panel).toMatchObject({ kind: "block", title: words["series.blockHead"](2), note: null });
            expect(panel?.kind === "block" && panel.block?.rows.map((row) => row.game.number)).toEqual([1, 2]);
        });

        it("says a failed read aloud and keeps the games it shows", () => {
            const scene = seriesScene(atGame(3), talking({ entries: [DECLARED_ENTRY], failed: true }));

            expect(scene?.panel).toMatchObject({ kind: "block", failed: true });
            expect(scene?.said).toBe(words["table.seriesListFailed"]);
        });

        it("opens the sheet of the game in place of the block, named by its number", () => {
            const view = gameSheetView(GIVEN_UP_SHEET, DECLARED_ENTRY.game);
            const scene = seriesScene(
                atGame(5),
                talking({ entries: [DECLARED_ENTRY], opened: DECLARED_ENTRY.number }, { view }),
            );

            expect(scene?.panel).toMatchObject({
                kind: "sheet",
                name: words["table.sheetTitle"]({ number: String(DECLARED_ENTRY.number) }),
                game: { number: DECLARED_ENTRY.number },
                view,
                eyes: true,
                note: null,
            });
        });

        it("shapes the game's course as the result does, from the same read", () => {
            const sheet = { view: gameSheetView(GIVEN_UP_SHEET, DECLARED_ENTRY.game), failed: false };
            const scene = seriesScene(
                atGame(5),
                talking({ entries: [DECLARED_ENTRY], opened: DECLARED_ENTRY.number }, sheet),
            );
            const { view, long, eyes, note, failed } = gameCourse(sheet, DECLARED_ENTRY.game);

            expect(scene?.panel).toMatchObject({ kind: "sheet", view, long, eyes, note, failed });
        });

        it("draws no card points for a Null game", () => {
            const view = gameSheetView(GIVEN_UP_SHEET, "null");
            const entry = { ...DECLARED_ENTRY, game: "null" } as const;
            const scene = seriesScene(atGame(5), talking({ entries: [entry], opened: entry.number }, { view }));

            expect(scene?.panel).toMatchObject({ kind: "sheet", eyes: false });
        });

        it("says a sheet that could not be read, aloud too", () => {
            const scene = seriesScene(
                atGame(5),
                talking({ entries: [DECLARED_ENTRY], opened: DECLARED_ENTRY.number }, { failed: true }),
            );

            expect(scene?.panel).toMatchObject({
                kind: "sheet",
                view: null,
                note: words["table.sheetFailed"],
                failed: true,
            });
            expect(scene?.said).toBe(words["table.sheetFailed"]);
        });

        it("shows the block while the game opened is not among those listed", () => {
            const scene = seriesScene(atGame(5), talking({ entries: [DECLARED_ENTRY], opened: 99 }));

            expect(scene?.panel?.kind).toBe("block");
        });

        it("is none while the list is closed, whatever it holds", () => {
            const closed = {
                ...talking({ entries: [DECLARED_ENTRY] }),
                list: { ...NOTHING_SERIES_TALK.list, entries: [DECLARED_ENTRY] },
            };

            expect(seriesScene(atGame(5), closed)?.panel).toBeNull();
        });
    });
});

describe("the games of an ended table", () => {
    it("writes the block of the games in the order played without a title of its own", () => {
        const second = { ...RAMSCH_ENTRY, number: 2 };
        const scene = closedGamesScene(talking({ entries: [{ ...DECLARED_ENTRY, number: 1 }, second] }));

        expect(scene.block).toMatchObject({ kind: "block", title: null });
        expect(scene.block.block?.rows.map((row) => row.game.number)).toEqual([1, 2]);
        expect([scene.opened, scene.said]).toEqual([null, null]);
    });

    it("opens the sheet of a game from the block, and none while the game is not among those listed", () => {
        const view = gameSheetView(GIVEN_UP_SHEET, "grand");
        const opened = closedGamesScene(
            talking({ entries: [DECLARED_ENTRY], opened: DECLARED_ENTRY.number }, { view }),
        );
        const unknown = closedGamesScene(talking({ entries: [DECLARED_ENTRY], opened: 99 }));

        expect([opened.opened?.game.number, opened.opened?.view]).toEqual([DECLARED_ENTRY.number, view]);
        expect(unknown.opened).toBeNull();
    });

    it("says a list that could not be read, aloud too", () => {
        const scene = closedGamesScene(talking({ failed: true }));

        expect([scene.block.note, scene.said]).toEqual([
            words["table.seriesListFailed"],
            words["table.seriesListFailed"],
        ]);
    });

    it("says a sheet that could not be read, aloud too", () => {
        const scene = closedGamesScene(
            talking({ entries: [DECLARED_ENTRY], opened: DECLARED_ENTRY.number }, { failed: true }),
        );

        expect(scene.said).toBe(words["table.sheetFailed"]);
    });
});
