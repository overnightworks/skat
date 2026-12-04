import { hasEleventhRow, type GameSheetView } from "#lib/gameSheet.ts";
import { gameRows, seatedNames, seriesCountText, type GameRow } from "#lib/series.ts";
import { tableRules } from "#lib/tableRules.ts";
import { words } from "#lib/words.ts";
import type { SeriesEntry } from "../../routes/(start)/seriesList.ts";
import type { Game, Table } from "../../routes/(start)/tables.ts";
import { skatblock, type Skatblock } from "./skatblock.ts";

/** What this page holds of the series' list and of the game opened from it, as `seriesList.svelte.ts` keeps it. */
export interface SeriesTalk {
    readonly list: {
        readonly open: boolean;
        readonly entries: readonly SeriesEntry[] | null;
        readonly failed: boolean;
        readonly opened: number | null;
    };
    readonly sheet: { readonly view: GameSheetView | null; readonly failed: boolean };
}

export const NOTHING_SERIES_TALK: SeriesTalk = {
    list: { open: false, entries: null, failed: false, opened: null },
    sheet: { view: null, failed: false },
};

/** The games still to come of a Bock round, the running one included, as the chip beside the list key says them. */
export interface BockChip {
    readonly word: string;
    readonly number: string;
    /** The number's accessible name. */
    readonly label: string;
}

/** The series as the block: its title and the games, none while they load; a sentence while the list is empty or failed. */
export interface BlockPanel {
    readonly kind: "block";
    readonly title: string | null;
    readonly block: Skatblock | null;
    readonly note: string | null;
    /** The note says the read failed. */
    readonly failed: boolean;
}

/** What a look draws of a game's course once its sheet is read, or the sentence that says it could not be. */
export interface GameCourse {
    readonly view: GameSheetView | null;
    /** The sheet has an eleventh row, the end line after ten tricks. */
    readonly long: boolean;
    /** The declared game's card points are drawn: a Null decides by no card points. */
    readonly eyes: boolean;
    readonly note: string | null;
    /** The note says the read failed. */
    readonly failed: boolean;
}

/** One game opened from the block: its row and its course. */
export interface SheetPanel extends GameCourse {
    readonly kind: "sheet";
    /** The sheet's accessible name. */
    readonly name: string;
    readonly game: GameRow;
}

/** What the table says of its series: the count on the list key, the Bock chip and, while the list is open, its panel. */
export interface SeriesScene {
    /** The list key's text: „Spiel {game} von {count}“. */
    readonly count: string;
    /** The accessible name of the list key and of the dialog it opens. */
    readonly name: string;
    readonly bock: BockChip | null;
    readonly panel: BlockPanel | SheetPanel | null;
    /** The sentence the table says aloud while a read of the open panel failed. */
    readonly said: string | null;
}

function bockChipOf(table: Table): BockChip | null {
    if (table.options === null) return null;
    const chip = tableRules(table.options, table.bock).chips.find((each) => each.id === "bock");
    return chip?.count == null ? null : { word: chip.word, number: chip.count.number, label: chip.count.label };
}

/**
 * A game's course from the read of its sheet, which the list's sheet and the result both draw; `game` is the declared
 * game, none for a Ramsch.
 */
export function gameCourse(talk: SeriesTalk["sheet"], game: Game | null): GameCourse {
    return {
        view: talk.view,
        long: talk.view !== null && hasEleventhRow(talk.view),
        eyes: talk.view?.count.kind === "declared" && game !== "null",
        note: talk.failed ? words["table.sheetFailed"] : null,
        failed: talk.failed,
    };
}

function sheetPanel(game: GameRow, talk: SeriesTalk["sheet"]): SheetPanel {
    return {
        kind: "sheet",
        name: words["table.sheetTitle"]({ number: String(game.number) }),
        game,
        ...gameCourse(talk, game.game),
    };
}

function blockNote(list: SeriesTalk["list"]): string | null {
    if (list.failed) return words["table.seriesListFailed"];
    return list.entries?.length === 0 ? words["table.seriesListEmpty"] : null;
}

function blockPanel(seated: ReadonlyMap<string, number>, list: SeriesTalk["list"]): BlockPanel {
    const entries = list.entries;
    return {
        kind: "block",
        title: entries === null ? null : words["series.blockHead"](entries.length),
        block: entries === null ? null : skatblock(entries, seated),
        note: blockNote(list),
        failed: list.failed,
    };
}

function openedSheet(talk: SeriesTalk): SheetPanel | null {
    const game = gameRows(talk.list.entries ?? []).find((row) => row.number === talk.list.opened);
    return game === undefined ? null : sheetPanel(game, talk.sheet);
}

function panelOf(table: Table, talk: SeriesTalk): SeriesScene["panel"] {
    if (!talk.list.open) return null;
    return openedSheet(talk) ?? blockPanel(seatedNames(table.chairs), talk.list);
}

/** The games of an ended table: its block in the order played, which lies on the page, and the game opened from it. */
export interface ClosedGames {
    /** The accessible name of the dialog the opened game lies in. */
    readonly name: string;
    readonly block: BlockPanel;
    readonly opened: SheetPanel | null;
    /** The sentence the page says aloud while a read failed. */
    readonly said: string | null;
}

/** The ended table's games from what the page holds of its list; nobody holds a chair, so the block has a column for each player of its games alone. */
export function closedGamesScene(talk: SeriesTalk): ClosedGames {
    // The card above the block already says how many games the series had.
    const block = { ...blockPanel(new Map(), talk.list), title: null };
    const opened = openedSheet(talk);
    const failed = [opened, block].find((part) => part?.failed === true);
    return { name: words["table.seriesList"], block, opened, said: failed?.note ?? null };
}

/** The series for a look; none before the first deal and once the standings take the count's place. */
export function seriesScene(table: Table, talk: SeriesTalk): SeriesScene | null {
    const count = seriesCountText(table);
    if (count === null) return null;
    const panel = panelOf(table, talk);
    return {
        count,
        name: words["table.seriesList"],
        bock: bockChipOf(table),
        panel,
        said: panel?.failed === true ? panel.note : null,
    };
}
