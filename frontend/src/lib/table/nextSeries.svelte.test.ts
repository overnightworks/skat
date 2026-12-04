import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import type { NextSettings, Options, Outcome, Table } from "../../routes/(start)/tables.ts";
import {
    cancelNextSeries,
    nextSeries,
    openNextSeries,
    reopenFromNewerSettings,
    saveNextSeries,
} from "./nextSeries.svelte.ts";
import { answerWith, requests } from "./tableAnswer.fixtures.ts";

const OFFICIAL: Options = {
    show_running_points: false,
    kontra: null,
    bock: null,
    ramsch: null,
    give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
};
const FIRST_SETTINGS: NextSettings = { game_count: 36, options: OFFICIAL, revision: 0 };

function endedAt(settings: NextSettings | null, changes: { viewer?: number; series?: number } = {}): Table {
    return {
        ...tableBetweenGames(
            changes.viewer ?? 1,
            seriesAt({ number: changes.series ?? 1, over: true, standings: [], next_settings: settings }),
        ),
        options: OFFICIAL,
    };
}

const send = (command: Promise<Outcome>): Promise<Outcome> => command;

describe("the next series' sheet", () => {
    beforeEach(() => {
        nextSeries.saving = false;
        cancelNextSeries();
    });

    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("opens at the table's series, from the settings it starts with, and closes again", () => {
        openNextSeries(endedAt(null, { series: 3 }), FIRST_SETTINGS);

        expect(nextSeries.changing).toEqual({ series: 3, initial: FIRST_SETTINGS, changed: false });

        cancelNextSeries();

        expect(nextSeries.changing).toBeNull();
    });

    it("starts anew from the settings another seat saved meanwhile, and says so", () => {
        openNextSeries(endedAt(FIRST_SETTINGS), FIRST_SETTINGS);
        const saved = { ...FIRST_SETTINGS, game_count: 48, revision: 1 };

        reopenFromNewerSettings(endedAt(saved));

        expect(nextSeries.changing).toEqual({ series: 1, initial: saved, changed: true });
    });

    it.each([
        ["no sheet is open", null, FIRST_SETTINGS, false],
        ["the settings did not change", FIRST_SETTINGS, FIRST_SETTINGS, false],
        ["a save of the sheet's own is under way", FIRST_SETTINGS, { ...FIRST_SETTINGS, revision: 1 }, true],
    ])("keeps the sheet as it is while %s", (_name, opened, saved, saving) => {
        if (opened !== null) openNextSeries(endedAt(opened), opened);
        nextSeries.saving = saving;
        const before = { ...nextSeries.changing };

        reopenFromNewerSettings(endedAt(saved));

        expect({ ...nextSeries.changing }).toEqual(before);
    });

    it("sends the settings for the series the sheet was opened at, and closes the sheet once the table took them", async () => {
        const table = endedAt(FIRST_SETTINGS, { series: 2 });
        answerWith(table);
        openNextSeries(table, FIRST_SETTINGS);

        const outcome = await saveNextSeries(table.id, send, "command-1", 48, undefined);

        expect(outcome.kind).toBe("table");
        expect(requests()[0]?.body).toMatchObject({
            command_id: "command-1",
            series: 2,
            settings: 0,
            series_length: 48,
        });
        expect([nextSeries.changing, nextSeries.saving]).toEqual([null, false]);
    });

    it("leaves the sheet open when the table refused the settings", async () => {
        const table = endedAt(FIRST_SETTINGS);
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 500 })));
        openNextSeries(table, FIRST_SETTINGS);

        const outcome = await saveNextSeries(table.id, send, "command-1", 48, undefined);

        expect(outcome.kind).toBe("failed");
        expect([nextSeries.changing === null, nextSeries.saving]).toEqual([false, false]);
    });

    it("sends nothing for a sheet that was closed meanwhile", async () => {
        answerWith(endedAt(FIRST_SETTINGS));

        const outcome = await saveNextSeries("a".repeat(32), send, "command-1", 48, undefined);

        expect([outcome.kind, vi.mocked(fetch).mock.calls.length]).toEqual(["failed", 0]);
    });
});
