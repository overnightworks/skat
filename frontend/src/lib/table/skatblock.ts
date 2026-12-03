import { withMinus } from "#lib/result.ts";
import { gameRows, type GameRow } from "#lib/series.ts";
import { words } from "#lib/words.ts";
import type { SeriesEntry } from "../../routes/(start)/seriesList.ts";

/** One player of the series, in the column that carries their name: the seat they first appear on. */
export interface SkatblockColumn {
    readonly name: string;
    readonly seat: number;
}

/** A running total as the block writes it: where a game counted for the player, and nowhere else. */
export interface SkatblockTotal {
    readonly total: string;
    readonly negative: boolean;
}

/** One game of the block, with each column's running total after it, written only in the columns the game counted for. */
export interface SkatblockRow {
    readonly game: GameRow;
    /** Played in a Bock round, so the game counted its Bock factor. */
    readonly bock: boolean;
    readonly cells: readonly (SkatblockTotal | null)[];
}

/** What stands in the foot under a column; the leader's total is circled, and so is every total that ties for it. */
export interface SkatblockFoot extends SkatblockTotal {
    readonly leads: boolean;
}

/** The series as a paper Skatblock: one column per player, one row per game in the order played, the totals below. */
export interface Skatblock {
    readonly columns: readonly SkatblockColumn[];
    readonly rows: readonly SkatblockRow[];
    readonly foot: readonly SkatblockFoot[];
}

interface Gain {
    readonly name: string;
    readonly seat: number;
    readonly score: number;
}

function nameOrNobody(name: string | null): string {
    return name ?? words["table.seriesNameless"];
}

// A declared game counts for its declarer alone; a Ramsch counts for every seat that scored.
function gainsOf(entry: SeriesEntry): readonly Gain[] {
    if (entry.kind === "declared") {
        return [{ name: nameOrNobody(entry.declarer_name), seat: entry.declarer_seat, score: entry.score }];
    }
    return entry.seats.map((seat, index) => ({ name: nameOrNobody(seat.name), seat: index + 1, score: seat.score }));
}

// Everyone the games name, then whoever sits now without a game yet, left to right by seat; a player who left keeps
// their column beside whoever took the chair.
function columnsOf(
    gains: readonly (readonly Gain[])[],
    seated: ReadonlyMap<string, number>,
): readonly SkatblockColumn[] {
    const seats = new Map<string, number>();
    for (const { name, seat } of gains.flat()) if (!seats.has(name)) seats.set(name, seat);
    for (const [name, seat] of seated) if (!seats.has(name)) seats.set(name, seat);
    return [...seats].map(([name, seat]) => ({ name, seat })).sort((first, second) => first.seat - second.seat);
}

function written(total: number): SkatblockTotal {
    return { total: withMinus(total), negative: total < 0 };
}

/**
 * The block of a series from the games the server lists, in the order they were played. `seated` names who holds a
 * chair now, by seat, so that a player who has not counted yet already has a column.
 */
export function skatblock(entries: readonly SeriesEntry[], seated: ReadonlyMap<string, number>): Skatblock {
    const gains = entries.map(gainsOf);
    const columns = columnsOf(gains, seated);
    const totals = new Map(columns.map((column) => [column.name, 0]));
    // `gameRows` lists the newest game first.
    const games = gameRows(entries).reverse();
    const rows = entries.map((entry, index): SkatblockRow => {
        const counted = (gains[index] as readonly Gain[]).filter((gain) => gain.score !== 0);
        for (const { name, score } of counted) totals.set(name, (totals.get(name) as number) + score);
        const names = new Set(counted.map((gain) => gain.name));
        return {
            game: games[index] as GameRow,
            bock: entry.bock_factor > 1,
            cells: columns.map((column) =>
                names.has(column.name) ? written(totals.get(column.name) as number) : null,
            ),
        };
    });
    const sums = columns.map((column) => totals.get(column.name) as number);
    const best = Math.max(...sums);
    const everyoneTies = sums.every((sum) => sum === best);
    return {
        columns,
        rows,
        foot: sums.map((sum) => ({ ...written(sum), leads: !everyoneTies && sum === best })),
    };
}
