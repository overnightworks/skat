import { bidRunBetween, type BidRun } from "#lib/bidRun.ts";
import { closeHand } from "#lib/closingTrick.ts";
import { closedHandOrdinal, cuesBetween, playedOutResultOrdinal, type Cue } from "#lib/cues.ts";
import { earlyDecidingTrick, type SheetTrick } from "#lib/gameSheet.ts";
import type { GameSheet, Table } from "../routes/(start)/tables.ts";

// A game sheet that is slower than this does not hold the result back.
const SHEET_WAIT_MILLISECONDS = 1500;

/** The last trick of a hand whose result waits for it: whether its declarer won, none in a Ramsch, and what shows the result. */
export type Closing = { declarerWon: boolean | null; whenResultShown: () => void };

/**
 * Shows a table with the cues that brought it. `saidWithinSeconds` is given for a word of a run: how long the voice has
 * for it before the next word, without end for the run's last.
 */
export type Presenter = (
    previous: Table | undefined,
    table: Table,
    cues: readonly Cue[],
    closing?: Closing,
    saidWithinSeconds?: number,
) => void;

/** How a run is shown: `tell` shows the word of a number, and `moveOn` shows what waited behind the run. */
export type RunTelling = { tell: (word: number, saidWithinSeconds: number) => void; moveOn: () => void };

/** Paces a run: tells its words one after another, the last too, and moves on once that one has stood. */
export type RunTeller = (run: BidRun, telling: RunTelling) => void;

/** The trick that decided the game of the result `ordinal` before its tenth, and whether its declarer won. */
export type DecidingTrick = { ordinal: number; trick: SheetTrick; declarerWon: boolean | null };

/** The seal on the card that took a hand's deciding trick: how the declarer's game ended. */
export type Seal = "won" | "lost";

/** The seal of a hand's deciding trick; a Ramsch has no declarer, and its last trick carries none. */
export function outcomeSeal(declarerWon: boolean | null): Seal | null {
    if (declarerWon === null) return null;
    return declarerWon ? "won" : "lost";
}

/** Shows the deciding trick on a page whose stage stood still. */
export type StillTrick = (deciding: DecidingTrick) => void;

// Whether the declarer won the result the table shows; a Ramsch has none.
function declarerWonOf(table: Table): boolean | null {
    return table.result?.kind === "declared" ? table.result.won : null;
}

export type TableShowing = {
    /** Takes the table the page was answered with as the one shown, so the first streamed table is compared with it. */
    begin: (table: Table) => void;
    show: (table: Table) => void;
    /** A dropped connection forgets the table shown: the first table after it stands still. */
    forget: () => void;
    end: () => void;
};

type Held = { queued: [Table, Table][] };

/** What the page lends a showing: how it shows a table, reads a sheet, asks the stage and tells a run. */
type ShowingPorts = {
    present: Presenter;
    readSheet: (ordinal: number) => Promise<GameSheet | null>;
    stageMoves: () => boolean;
    showStillTrick: StillTrick;
    tellRun: RunTeller;
};

// What a showing remembers between tables: the tables held back behind a closing or a run, and how often the page ended,
// so a sheet read before an end shows nothing after it.
type ShowingState = { holding: Held | null; ends: number };

type Showing = { ports: ShowingPorts; state: ShowingState };

function showAfter(showing: Showing, previous: Table | undefined, table: Table): void {
    const { ports, state } = showing;
    if (state.holding !== null && previous !== undefined) {
        state.holding.queued.push([previous, table]);
        return;
    }
    state.holding = null;
    if (previous === undefined) {
        presentAtOnce(showing, previous, table);
        return;
    }
    const ordinal = closedHandOrdinal(previous, table);
    if (ordinal === null) showAtItsPace(showing, previous, table);
    else if (ports.stageMoves()) closeAtItsLastTrick(showing, previous, table, ordinal);
    else presentAtOnce(showing, previous, table);
}

function presentAtOnce(showing: Showing, previous: Table | undefined, table: Table): void {
    showing.ports.present(previous, table, cuesBetween(previous, table));
    showResultStill(showing, table);
}

// The result of a played-out hand that shows at once, with no closing on the stage before it.
function showResultStill(showing: Showing, table: Table): void {
    const ordinal = playedOutResultOrdinal(table);
    if (ordinal !== null) showEarlyTrickOnceRead(showing, showing.ports.readSheet(ordinal), table, ordinal);
}

// A result shown with no closing before it carries the trick that decided its game early, once the sheet has come.
function showEarlyTrickOnceRead(
    { ports, state }: Showing,
    reading: Promise<GameSheet | null>,
    table: Table,
    ordinal: number,
): void {
    const readAt = state.ends;
    void reading.then((sheet) => {
        const trick = earlyDecidingTrick(sheet);
        if (trick !== null && readAt === state.ends)
            ports.showStillTrick({ ordinal, trick, declarerWon: declarerWonOf(table) });
    });
}

function showQueued(showing: Showing, queued: readonly [Table, Table][]): void {
    for (const [previous, table] of queued) showAfter(showing, previous, table);
}

// The words of a run are told one by one, each on the table as it stood after it; the last word brings the table
// the update brought, with every other cue of the update. What arrived meanwhile follows when the run moves on,
// so the last word is shown on its own.
function showAtItsPace(showing: Showing, previous: Table, table: Table): void {
    const { ports, state } = showing;
    const cues = cuesBetween(previous, table);
    const said = cues.filter((cue) => cue.kind === "bid-said");
    const run = ports.stageMoves() ? bidRunBetween(previous, table, said) : null;
    if (run === null) {
        ports.present(previous, table, cues);
        return;
    }
    const hold: Held = { queued: [] };
    state.holding = hold;
    const last = said.length - 1;
    let told = previous;
    ports.tellRun(run, {
        tell: (word, saidWithinSeconds) => {
            if (state.holding !== hold) return;
            const before = told;
            told = word < last ? (run.tables[word] as Table) : table;
            const brought =
                word < last ? [said[word] as Cue] : cues.filter((cue) => cue.kind !== "bid-said" || cue === said[last]);
            ports.present(before, told, brought, undefined, saidWithinSeconds);
        },
        moveOn: () => {
            if (state.holding !== hold) return;
            state.holding = null;
            showQueued(showing, hold.queued);
        },
    });
}

function closeAtItsLastTrick(showing: Showing, previous: Table, table: Table, ordinal: number): void {
    const { ports, state } = showing;
    const hold: Held = { queued: [] };
    state.holding = hold;
    let slowTimer: ReturnType<typeof setTimeout> | undefined;
    const slow = new Promise<null>((resolve) => {
        slowTimer = setTimeout(resolve, SHEET_WAIT_MILLISECONDS, null);
    });
    const reading = ports.readSheet(ordinal);
    void Promise.race([reading, slow]).then((sheet) => {
        clearTimeout(slowTimer);
        if (state.holding === hold) closeWithSheet(showing, hold, { previous, table, ordinal, reading }, sheet);
    });
}

// The closing once its sheet has come, or its wait has run out: the last trick is drawn when the stage moves and the
// sheet holds one, else the result shows at once.
function closeWithSheet(
    showing: Showing,
    hold: Held,
    closing: { previous: Table; table: Table; ordinal: number; reading: Promise<GameSheet | null> },
    sheet: GameSheet | null,
): void {
    const { ports, state } = showing;
    const { previous, table, ordinal, reading } = closing;
    const cues = cuesBetween(previous, table);
    const held = ports.stageMoves() ? closeHand(previous, table, sheet) : null;
    const trickCues = held === null ? [] : cuesBetween(previous, held);
    if (held === null || !trickCues.some((cue) => cue.kind === "trick-taken")) {
        state.holding = null;
        ports.present(previous, table, cues);
        showEarlyTrickOnceRead(showing, reading, table, ordinal);
        showQueued(showing, hold.queued);
        return;
    }
    const isResult = (cue: Cue): boolean => cue.kind === "result-appeared";
    ports.present(previous, held, [...trickCues, ...cues.filter((cue) => !isResult(cue))], {
        declarerWon: declarerWonOf(table),
        whenResultShown: () => {
            if (state.holding !== hold) return;
            state.holding = null;
            ports.present(held, table, cues.filter(isResult));
            showQueued(showing, hold.queued);
        },
    });
}

/**
 * Shows each table the stream brings. The table that follows the last card has no hand, so the last trick is drawn from
 * the game's sheet, rests and sweeps as any trick, and the result of the game appears when the stage has settled; the
 * tables that arrive meanwhile wait behind it. A stage that stands still shows the result at once, and so does a closing
 * whose sheet is slow or draws no trick taken; a game decided before its tenth trick then shows that trick once the
 * sheet has come. So does a result the page shows from its first table, after a load or a dropped connection, as no
 * closing played before it. An update that brings several words of an auction tells them one after another while the
 * stage moves, each on the table as it stood then, and the tables that arrive meanwhile wait until its last word has
 * stood.
 */
export function tableShowing(
    present: Presenter,
    readSheet: (ordinal: number) => Promise<GameSheet | null>,
    stageMoves: () => boolean,
    showStillTrick: StillTrick,
    tellRun: RunTeller,
): TableShowing {
    let shown: Table | undefined;
    const showing: Showing = {
        ports: { present, readSheet, stageMoves, showStillTrick, tellRun },
        state: { holding: null, ends: 0 },
    };
    return {
        begin: (table) => {
            shown = table;
            showResultStill(showing, table);
        },
        show: (table) => {
            showAfter(showing, shown, table);
            shown = table;
        },
        forget: () => {
            shown = undefined;
        },
        end: () => {
            showing.state.holding = null;
            showing.state.ends += 1;
        },
    };
}
