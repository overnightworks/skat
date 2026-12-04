import { abortView } from "#lib/abort.ts";
import {
    giveUpAsk,
    giveUpOffered,
    giveUpView,
    openCardsMark,
    playOpenKey,
    shortenKey,
    type AnswerMark,
    type AskView,
    type GiveUpAnswer,
} from "#lib/giveUp.ts";
import { firstCardWait } from "#lib/kontra.ts";
import { seriesEndAsk, seriesEndMarks, seriesEndOffered } from "#lib/series.ts";
import type { AbortAnswer, SeriesEndAnswer, Table } from "../../routes/(start)/tables.ts";

/** The question a standing request puts to the table: the proposal to end the series comes first and the vote to abort next, as on today's page. */
export type RequestScene =
    | { readonly kind: "series-end"; readonly ask: AskView<SeriesEndAnswer>; readonly busy: boolean }
    | { readonly kind: "abort"; readonly ask: AskView<AbortAnswer>; readonly busy: boolean }
    | { readonly kind: "give-up"; readonly ask: AskView<GiveUpAnswer>; readonly busy: boolean };

/** The rows of the menu's game group the table offers the viewer. */
export interface GameRows {
    /** The declarer's „Abkürzen“. */
    readonly shorten: boolean;
    /** An opponent's „Offen spielen“. */
    readonly playOpen: boolean;
    readonly giveUp: boolean;
    readonly abort: boolean;
    /** „Serie beenden“, between two games. */
    readonly endSeries: boolean;
    /** A step sent from this version is under way, so no row takes a tap. */
    readonly busy: boolean;
    /** The table's version, which puts a two-tap row back to rest when a newer table arrives. */
    readonly version: number;
}

/** The standing request as every viewer reads it; none while no request stands. */
export function requestScene(table: Table, sentFrom: number | null): RequestScene | null {
    const busy = sentFrom === table.version;
    const seriesEnd = seriesEndAsk(table);
    if (seriesEnd !== null) return { kind: "series-end", ask: seriesEnd, busy };
    const abort = abortView(table).ask;
    if (abort !== null) return { kind: "abort", ask: abort, busy };
    const view = giveUpView(table);
    return view === null ? null : { kind: "give-up", ask: giveUpAsk(view), busy };
}

/** The game rows of the menu, each offered by the table's own rules. */
export function gameRows(table: Table, sentFrom: number | null): GameRows {
    return {
        shorten: shortenKey(table),
        playOpen: playOpenKey(table),
        giveUp: giveUpOffered(table),
        abort: abortView(table).offered,
        endSeries: seriesEndOffered(table),
        busy: sentFrom === table.version,
        version: table.version,
    };
}

/** What the chair at `seat` carries of a question to the table: the series' end's, the request's or the vote's mark, else the open cards', then the first card's cross. */
export function chairMarks(table: Table, seat: number): readonly AnswerMark[] {
    const request =
        seriesEndMarks(table).get(seat) ??
        (giveUpView(table)?.marks ?? abortView(table).marks).get(seat) ??
        openCardsMark(table, seat);
    const cross = firstCardWait(table)?.marks.get(seat);
    return [request, cross].filter((mark) => mark !== undefined);
}

/** Whether the seat's cards are held back, as the dimming says: a give-up holds them, and the leader's wait for the first card. */
export function cardsHeld(table: Table, seat: number | undefined): boolean {
    return giveUpView(table)?.cardsHeld === true || firstCardWait(table)?.held(seat) === true;
}
