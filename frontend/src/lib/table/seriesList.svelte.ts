import { untrack } from "svelte";
import { gameSheetView, type GameSheetView } from "#lib/gameSheet.ts";
import { readSeriesList, type SeriesEntry } from "../../routes/(start)/seriesList.ts";
import { seriesCountText } from "#lib/series.ts";
import { readGameSheet, type Game, type Table } from "../../routes/(start)/tables.ts";

/** What this page holds of the series' list: whether it is open, the games the server lists, and the game opened from it. */
export const seriesList = $state<{
    open: boolean;
    entries: SeriesEntry[] | null;
    failed: boolean;
    /** The number of the game whose sheet replaces the list in its panel, until the way back. */
    opened: number | null;
}>({ open: false, entries: null, failed: false, opened: null });

/** The list opens empty: the games load while it shows. */
export function openList(): void {
    seriesList.open = true;
    seriesList.entries = null;
    seriesList.failed = false;
    seriesList.opened = null;
}

export function closeList(): void {
    seriesList.open = false;
}

export function openGame(number: number): void {
    openedSheet.clear();
    seriesList.opened = number;
}

/** The way back from a game's sheet to the list. */
export function back(): void {
    seriesList.opened = null;
}

/**
 * Reads the list while it is open, which a page calls from an effect that reads the table it shows: the table is a new
 * object with each version, so the list is read again whenever the table moves on. A read that fails keeps the games
 * already shown and says so.
 */
export function rereadWhileOpen(table: { readonly id: string }): (() => void) | undefined {
    if (!seriesList.open) return undefined;
    let current = true;
    void readSeriesList(table.id).then((entries) => {
        if (!current) return;
        seriesList.failed = entries === null;
        seriesList.entries = entries ?? seriesList.entries;
    });
    return () => {
        current = false;
    };
}

/**
 * Reads the games of an ended table once, which a page calls from an effect that reads its id. The list stands open for
 * as long as the page shows the ended table, and a read that fails says so.
 */
export function readClosedList(id: string): () => void {
    openList();
    let current = true;
    void readSeriesList(id).then((entries) => {
        if (!current) return;
        seriesList.failed = entries === null;
        seriesList.entries = entries;
    });
    return () => {
        current = false;
        closeList();
    };
}

/** One game's sheet as the server lists it, read once for the game `read` names; the newest read wins. */
export class GameSheetLoad {
    view = $state<GameSheetView | null>(null);
    failed = $state(false);

    clear(): void {
        this.view = null;
        this.failed = false;
    }

    /** Starts the read and returns what ends it, so a sheet that arrives after a newer read or a close is dropped. */
    read(id: string, number: number, game: Game | null): () => void {
        this.clear();
        let current = true;
        void readGameSheet(id, number).then((sheet) => {
            if (!current) return;
            this.failed = sheet === null;
            this.view = sheet === null ? null : gameSheetView(sheet, game);
        });
        return () => {
            current = false;
        };
    }
}

/** The sheet of the game opened from the list. */
export const openedSheet = new GameSheetLoad();

/** Reads the sheet of the opened game, which a page calls from an effect of its own. */
export function readOpenedSheet(id: string): (() => void) | undefined {
    const number = seriesList.open ? seriesList.opened : null;
    // The games listed again do not read the sheet again.
    const entry = untrack(() => seriesList.entries)?.find((each) => each.number === number);
    if (entry === undefined) return undefined;
    return openedSheet.read(id, entry.number, entry.kind === "declared" ? entry.game : null);
}

/** A table that shows no count has no list: it closes when the series ends or the page leaves the table. */
export function settleList(table: Table): void {
    if (seriesCountText(table) === null) closeList();
}
