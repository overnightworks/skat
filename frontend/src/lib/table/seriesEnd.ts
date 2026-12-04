import { closedStandings } from "#lib/closed.ts";
import {
    changeableSettingsOf,
    nextSeriesLine,
    seriesEndAnswerBy,
    standingsView,
    stopOffered,
    takenBackLine,
    type NextSeriesLine,
    type StandingRow,
} from "#lib/series.ts";
import { seriesNumberOf } from "../../routes/(start)/seriesCommands.ts";
import type { Ended, NextSettings, Table } from "../../routes/(start)/tables.ts";
import { weiterKeyOf, type WeiterKey } from "./result.ts";

/** The next series' sheet a seated person opened: the series it was opened at, the settings it started from, and whether others saved meanwhile. */
export interface NextSeriesChange {
    readonly series: number;
    readonly initial: NextSettings;
    /** Another seat saved settings while the sheet was open, so it starts anew from the saved ones. */
    readonly changed: boolean;
}

/** The next series' sheet while it is open. */
export interface NextSheet {
    readonly initial: NextSettings;
    readonly changed: boolean;
    /** Whose „Neue Serie“ a save takes back, as the sheet says it. */
    readonly takenBack: string | null;
}

/** What the series' end says of the next series: its line, who may change it, the minute to answer in and the open sheet. */
export interface NextSeriesPart {
    /** None while the table cannot name the next series' rules. */
    readonly line: NextSeriesLine | null;
    /** The settings the viewer may change, none for a watcher. */
    readonly changeable: NextSettings | null;
    /** The instant a seat that has not chosen „Neue Serie“ ends the table; none until the first seat chose it. */
    readonly answerBy: string | null;
    readonly sheet: NextSheet | null;
}

/** The standings card of a series that ended, the same for the live table and for the ended table's link. */
export interface EndCard {
    readonly heading: string;
    readonly sub: string;
    /** The ranks top down; the winner's row is marked. */
    readonly rows: readonly StandingRow[];
}

/** „Aufhören“ at the series' end. `pressable` is false while a step is under way. */
export interface StopKey {
    readonly pressable: boolean;
}

/** The closing page of a series as every viewer reads it: the ranks, the next series, and the keys that go on. */
export interface SeriesEndScene extends EndCard {
    readonly next: NextSeriesPart;
    /** „Neue Serie“, or who the table waits for; none for a watcher. */
    readonly weiter: WeiterKey | null;
    /** The viewer sits at no chair, so the page reads „Nur zuschauen“ in the keys' place. */
    readonly watching: boolean;
    readonly stop: StopKey | null;
    /** What the table says aloud when the series ends. */
    readonly sentence: string;
}

/** The sheet the viewer opened for this series, while the table still holds the settings it changes. */
function sheetOf(table: Table, changing: NextSeriesChange | null): NextSheet | null {
    if (changing === null || changing.series !== seriesNumberOf(table) || changeableSettingsOf(table) === null) {
        return null;
    }
    return { initial: changing.initial, changed: changing.changed, takenBack: takenBackLine(table) };
}

/** The series' end; none while no standings stand. */
export function seriesEndScene(
    table: Table,
    sentFrom: number | null,
    changing: NextSeriesChange | null,
): SeriesEndScene | null {
    const standings = standingsView(table);
    if (standings === null) return null;
    const weiter = weiterKeyOf(table, sentFrom);
    return {
        heading: standings.heading,
        sub: standings.sub,
        rows: standings.rows,
        next: {
            line: nextSeriesLine(table),
            changeable: changeableSettingsOf(table),
            answerBy: seriesEndAnswerBy(table),
            sheet: sheetOf(table, changing),
        },
        weiter,
        watching: weiter === null,
        stop: stopOffered(table) ? { pressable: sentFrom !== table.version } : null,
        sentence: `${standings.heading}. ${standings.sub}`,
    };
}

/** The ended table's card; none for a table that finished no game. */
export function closedSeriesScene(ended: Ended): EndCard | null {
    return closedStandings(ended);
}
