import { describe, expect, it } from "vitest";
import { seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Ended, NextSettings, Options, Standing, Table } from "../../routes/(start)/tables.ts";
import { closedSeriesScene, seriesEndScene, type NextSeriesChange } from "./seriesEnd.ts";

const STANDINGS: Standing[] = [
    { display_name: "player 1", seat: 1, kind: "person", total: 502, won: 10, lost: 4, place: 1 },
    { display_name: "player 2", seat: 2, kind: "agent", total: -365, won: 7, lost: 3, place: 2 },
    { display_name: "player 9", seat: 3, kind: "person", total: 118, won: 4, lost: 1, place: 3 },
];
const OFFICIAL: Options = {
    show_running_points: false,
    kontra: null,
    bock: null,
    ramsch: null,
    give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
};
const SETTINGS: NextSettings = { game_count: 36, options: OFFICIAL, revision: 4 };

function ended(viewer: number, changes: Parameters<typeof seriesAt>[0] = {}, ready: number[] = []): Table {
    return {
        ...tableBetweenGames(
            viewer,
            seriesAt({ over: true, standings: STANDINGS, game_number: 36, next_settings: SETTINGS, ...changes }),
            ready,
        ),
        options: SETTINGS.options,
    };
}

function sentFrom(table: Table, version: number | null = null) {
    return seriesEndScene(table, version, null);
}

describe("the series' end", () => {
    it("is none while no standings stand", () => {
        expect(sentFrom(tableBetweenGames(1, seriesAt()))).toBeNull();
    });

    it("heads the ranks with the heading and the games' count and says them aloud once", () => {
        const scene = sentFrom(ended(1));

        expect(scene).toMatchObject({
            heading: words["table.seriesEnded"],
            sub: words["table.seriesGames"](36),
            sentence: `${words["table.seriesEnded"]}. ${words["table.seriesGames"](36)}`,
        });
    });

    it("ranks the accounts with the winner marked, the agent named as one and a player who left gone", () => {
        const rows = sentFrom(ended(1))?.rows;

        expect(rows?.map((row) => [row.place, row.name, row.winner, row.agent, row.gone])).toEqual([
            [1, words["table.sideYou"], true, false, false],
            [2, "player 2", false, true, false],
            [3, "player 9", false, false, true],
        ]);
    });

    describe("the keys that go on", () => {
        it("gives a seated player „Neue Serie“ to tap, which is not pressable while a step is under way", () => {
            const table = ended(1);

            expect(sentFrom(table)?.weiter).toEqual({ kind: "tap", word: words["table.newSeries"], pressable: true });
            expect(sentFrom(table, table.version)?.weiter).toMatchObject({ kind: "tap", pressable: false });
        });

        it("says whom the table waits for once the viewer tapped", () => {
            const scene = sentFrom(ended(1, {}, [1]));

            expect(scene?.weiter).toEqual({
                kind: "wait",
                text: words["table.waitingFor"]({ names: "player 2 und player 3" }),
            });
        });

        it("gives a watcher no key and says so, and offers no „Aufhören“", () => {
            const scene = sentFrom(ended(0));

            expect([scene?.weiter, scene?.watching, scene?.stop]).toEqual([null, true, null]);
        });

        it("offers a seated player „Aufhören“, not pressable while a step is under way", () => {
            const table = ended(2);

            expect([sentFrom(table)?.stop, sentFrom(table, table.version)?.stop]).toEqual([
                { pressable: true },
                { pressable: false },
            ]);
            expect(sentFrom(table)?.watching).toBe(false);
        });
    });

    describe("the next series", () => {
        it("carries the line and the minute left once a seat chose it, and lets a seated player change it", () => {
            const answerBy = "2026-11-19T12:01:00Z";
            const next = sentFrom(ended(1, { new_series_answer_by: answerBy }))?.next;

            expect(next).toMatchObject({
                line: { length: words["table.seriesGames"](36) },
                changeable: SETTINGS,
                answerBy,
                sheet: null,
            });
        });

        it("has no minute before a seat chose it and lets a watcher only read the line", () => {
            const next = sentFrom(ended(0))?.next;

            expect([next?.answerBy, next?.changeable]).toEqual([null, null]);
        });

        it("opens the sheet the viewer opened at this series, with whose „Neue Serie“ a save takes back", () => {
            const changing: NextSeriesChange = { series: 1, initial: SETTINGS, changed: true };

            const next = seriesEndScene(ended(1, {}, [2]), null, changing)?.next;

            expect(next?.sheet).toEqual({
                initial: SETTINGS,
                changed: true,
                takenBack: words["table.nextSeriesTakeBack"]({ names: "player 2s" }),
            });
        });

        it.each([
            ["of another series", { series: 2, initial: SETTINGS, changed: false }, 1],
            ["of a watcher, who may not change it", { series: 1, initial: SETTINGS, changed: false }, 0],
        ])("shows no sheet %s", (_name, changing, viewer) => {
            expect(seriesEndScene(ended(viewer), null, changing)?.next.sheet).toBeNull();
        });
    });
});

describe("the ended table's card", () => {
    const ENDED: Ended = {
        reason: "empty",
        empty_seconds: 300,
        unplayed_days: null,
        closed_by_name: null,
        standings: STANDINGS,
        game_count: 12,
    };

    it("is the standings of the last series whatever the reason, ranked as the series' end ranks them", () => {
        const card = closedSeriesScene(ENDED);

        expect(card).toMatchObject({ heading: words["closed.seriesEnded"], sub: words["table.seriesGames"](12) });
        expect(card?.rows.map((row) => [row.place, row.name])).toEqual([
            [1, "player 1"],
            [2, "player 2"],
            [3, "player 9"],
        ]);
    });

    it("is none for a table that finished no game", () => {
        expect(closedSeriesScene({ ...ENDED, standings: null, game_count: null })).toBeNull();
    });
});
