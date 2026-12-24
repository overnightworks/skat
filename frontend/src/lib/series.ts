import { possessive, type SeatNotice } from "#lib/openChair.ts";
import { facesOf, namesOf, type AnswerMark, type AskButton, type AskView } from "#lib/giveUp.ts";
import { declaredResult, levelWord, ramschResultView, withMinus } from "#lib/result.ts";
import { tableRules, type RuleChip } from "#lib/tableRules.ts";
import { listFormat, words } from "#lib/words.ts";
import type { SeriesEntry } from "../routes/(start)/seriesList.ts";
import {
    gameLabel,
    type Chair,
    type Game,
    type NextSettings,
    type Series,
    type SeriesEndAnswer,
    type Standing,
    type Table,
} from "../routes/(start)/tables.ts";

// The series as the table answers it: the page counts, asks and ranks what the server decided and decides no rule.
export function seriesOver(table: Table): boolean {
    return table.series?.over === true;
}

// The series while the felt counts its games: none before the first deal and none once the standings take their place.
function countedSeries(table: Table): Series | null {
    const series = table.series;
    return series === null || series.over || series.game_number === 0 ? null : series;
}

// The quiet mark on the felt, while the series counts its games.
export function seriesCountText(table: Table): string | null {
    const series = countedSeries(table);
    if (series === null) return null;
    return words["table.seriesCount"]({ game: String(series.game_number), count: series.game_count });
}

// The game a deal names in the badge, while the series counts its games.
export function seriesGameText(table: Table): string | null {
    const series = countedSeries(table);
    return series === null ? null : words["table.seriesGame"]({ game: String(series.game_number) });
}

const SERIES_END_BUTTONS: AskButton<SeriesEndAnswer>[] = [
    { answer: "agree", word: words["table.yes"], icon: "check", primary: true },
    { answer: "refuse", word: words["table.no"], icon: "cross", primary: false },
];

// The plaque of a standing proposal to end the series: the other two see Ja and Nein, whoever proposed or said yes waits
// for the rest by name, and a watcher is told who proposed. A chair freed after the proposal is answered by whoever sits
// there next, so the wait names and shows only those seated, and with every asked chair free it waits for players.
export function seriesEndAsk(table: Table): AskView<SeriesEndAnswer> | null {
    const proposal = table.series?.end_proposal;
    if (!proposal) return null;
    const viewerSeat = table.chairs.find((chair) => chair.is_mine)?.seat;
    const answeredSeats = new Set(proposal.agreed_seats);
    const waitingSeats = table.chairs.map((chair) => chair.seat).filter((seat) => !answeredSeats.has(seat));
    if (viewerSeat !== undefined && answeredSeats.has(viewerSeat)) {
        const faces = facesOf(table.chairs, waitingSeats);
        const names = namesOf(faces);
        const text = faces.length > 0 ? words["table.waitingFor"]({ names }) : words["table.waitingForPlayers"];
        return { text, faces, waits: true, buttons: [], answerBy: proposal.answer_by };
    }
    // The proposal goes with its proposer's chair, so a standing one names a seated proposer.
    const proposers = facesOf(table.chairs, [proposal.proposer_seat]);
    return {
        text: words["table.wantsToEndSeries"]({ name: namesOf(proposers) }),
        faces: proposers,
        waits: false,
        buttons: viewerSeat === undefined ? [] : SERIES_END_BUTTONS,
        answerBy: proposal.answer_by,
    };
}

// The mark each seat of the standing proposal carries at its chair: yes or still to answer; after a no, or a silent
// minute, the seats that refused wear a cross until the next hand.
export function seriesEndMarks(table: Table): ReadonlyMap<number, AnswerMark> {
    const series = table.series;
    if (!series) return new Map();
    const proposal = series.end_proposal;
    if (proposal === null) return new Map(series.end_refused_seats.map((seat) => [seat, "declined"]));
    return new Map(
        table.chairs
            .filter((chair) => chair.occupant_name !== null)
            .map((chair) => [chair.seat, proposal.agreed_seats.includes(chair.seat) ? "agreed" : "unanswered"]),
    );
}

// The line that names who refused the proposal, until the next hand; null while none did or one stands.
export function seriesRefusalNotice(table: Table): SeatNotice | null {
    const series = table.series;
    if (series?.end_proposal !== null || series.end_refused_seats.length === 0) return null;
    const faces = facesOf(table.chairs, series.end_refused_seats);
    if (faces.length === 0) return null;
    const names = namesOf(faces);
    return {
        text:
            faces.length === 1 ? words["table.refusedToEndOne"]({ names }) : words["table.refusedToEndMany"]({ names }),
        initials: faces.map((face) => face.initial),
        seat: null,
        occupied: true,
    };
}

// A proposal to end the series stands and asks the table, which takes the last game's result off the stage.
export function seriesEndProposed(table: Table): boolean {
    return table.series?.end_proposal != null;
}

// A proposal stands or has just been refused: the table shows that question in place of the last game's result.
export function seriesEndOnStage(table: Table): boolean {
    return seriesEndProposed(table) || (table.series?.end_refused_seats.length ?? 0) > 0;
}

export type SeriesEndView = {
    ask: AskView<SeriesEndAnswer> | null;
    marks: ReadonlyMap<number, AnswerMark>;
    onStage: boolean;
    refusal: SeatNotice | null;
};

// What the table draws of a proposal to end the series and of its refusal.
export function seriesEndView(table: Table): SeriesEndView {
    return {
        ask: seriesEndAsk(table),
        marks: seriesEndMarks(table),
        onStage: seriesEndOnStage(table),
        refusal: seriesRefusalNotice(table),
    };
}

// The key that proposes the end: a seated member between two games, when no proposal stands.
export function seriesEndOffered(table: Table): boolean {
    const series = table.series;
    if (series === null || series.over || series.game_number === 0 || series.end_proposal !== null) return false;
    if (series.end_refused_seats.length > 0) return false;
    return table.hand === null && table.chairs.some((chair) => chair.is_mine);
}

export type StandingRow = {
    place: number;
    name: string;
    initial: string;
    // The chair the account last held in the series, whose colour its dot wears, and whether it sat there as an agent.
    seat: number;
    agent: boolean;
    total: string;
    winner: boolean;
    // Left the series: no chair of the table is theirs any more.
    gone: boolean;
};
export type StandingsView = {
    heading: string;
    sub: string;
    rows: StandingRow[];
    // The chairs of whoever stands first, which the table marks.
    winnerSeats: ReadonlySet<number>;
};

const FIRST_PLACE = 1;

// The people who hold a chair, by name, with the seat each holds.
export function seatedNames(chairs: readonly Chair[]): ReadonlyMap<string, number> {
    return new Map(
        chairs.flatMap((chair) => (chair.occupant_name === null ? [] : [[chair.occupant_name, chair.seat] as const])),
    );
}

// Whether a name has left: no chair holds it any more. With no `seated` given nobody is judged to have left, as at a
// table that has ended.
export function hasLeft(name: string, seated: ReadonlyMap<string, number> | null): boolean {
    return seated !== null && !seated.has(name);
}

// One account's place as the server ranked it. `seated` names the accounts that still hold a chair, by seat. The `viewer` account reads „Du“ on its own row.
export function standingRow(
    standing: Standing,
    seated: ReadonlyMap<string, number> | null,
    viewer: string | null = null,
): StandingRow {
    const name = standing.display_name ?? words["table.seriesNameless"];
    return {
        place: standing.place,
        name: standing.display_name !== null && standing.display_name === viewer ? words["table.sideYou"] : name,
        initial: name.slice(0, 1),
        seat: standing.seat,
        agent: standing.kind === "agent",
        total: withMinus(standing.total),
        winner: standing.place === FIRST_PLACE,
        gone: hasLeft(name, seated),
    };
}

// The end of the series: every account of its list ranked as the server ranked it; the same for every viewer.
export function standingsView(table: Table): StandingsView | null {
    const series = table.series;
    if (series?.standings == null) return null;
    const seated = seatedNames(table.chairs);
    const viewer = table.chairs.find((chair) => chair.is_mine)?.occupant_name ?? null;
    const rows = series.standings.map((standing) => standingRow(standing, seated, viewer));
    const winnerSeats = new Set(
        series.standings
            .filter((standing) => standing.place === FIRST_PLACE)
            .flatMap((standing) => seated.get(standing.display_name ?? "") ?? []),
    );
    return {
        heading: words["table.seriesEnded"],
        sub: words["table.seriesGames"](series.game_number),
        rows,
        winnerSeats,
    };
}

// „Aufhören“ ends the table once the series is over, from any seated chair; a watcher of the standings has no such key.
export function stopOffered(table: Table): boolean {
    return seriesOver(table) && table.chairs.some((chair) => chair.is_mine);
}

export type NextSeriesLine = { length: string; chips: RuleChip[] };

// What the next series begins with: the settings a seat saved for it, else the table's length and rules, which the
// series end carries over.
export function nextSeriesLine(table: Table): NextSeriesLine | null {
    if (!seriesOver(table) || table.options === null || table.series === null) return null;
    const saved = table.series.next_settings;
    return {
        length: words["table.seriesGames"](saved?.game_count ?? table.series.game_count),
        chips: tableRules(saved?.options ?? table.options, null).chips,
    };
}

// The settings the sheet starts from and the revision a „Neue Serie“ names: what the next series begins with.
export function nextSettingsOf(table: Table): NextSettings | null {
    if (!seriesOver(table) || table.options === null || table.series === null) return null;
    return table.series.next_settings ?? { game_count: table.series.game_count, options: table.options, revision: 0 };
}

// The revision a „Neue Serie“ names; the first, 0, while the table cannot name settings.
export function nextSettingsRevisionOf(table: Table): number {
    return nextSettingsOf(table)?.revision ?? 0;
}

// Seated members change the next series' settings, which a watcher of the standings only reads; null for a watcher.
export function changeableSettingsOf(table: Table): NextSettings | null {
    return table.chairs.some((chair) => chair.is_mine) ? nextSettingsOf(table) : null;
}

// Whose „Neue Serie“ a save takes back, as the sheet says it: the other seats that chose it, in the order of their
// chairs; null when no other seat has chosen.
export function takenBackLine(table: Table): string | null {
    const owners = table.chairs.flatMap((chair) =>
        chair.ready && !chair.is_mine && chair.occupant_name !== null ? [possessive(chair.occupant_name)] : [],
    );
    return owners.length === 0 ? null : words["table.nextSeriesTakeBack"]({ names: listFormat.format(owners) });
}

// The instant a seat that has not chosen „Neue Serie“ ends the table; null until the first seat chose it.
export function seriesEndAnswerBy(table: Table): string | null {
    return seriesOver(table) ? (table.series?.new_series_answer_by ?? null) : null;
}

// A page that showed the live table returns to the lobby once „Aufhören“ or a silent minute ended it, which stores a
// close that names nobody; a page that opens the link of such a table stays and shows the ended table.
export function returnsToLobby(previous: Table | undefined, table: Table): boolean {
    return previous?.ended === null && table.ended?.reason === "closed" && table.ended.closed_by_name === null;
}

// A result, the standings or a Ramsch's reckoning stands on the table.
export function resultOnStage(table: Table): boolean {
    return standingsView(table) !== null || declaredResult(table) !== null || ramschResultView(table) !== null;
}

export type GameRow = {
    number: number;
    name: string;
    // The seat the row names, whose colour its dot wears: a declared game's declarer, a Ramsch's subject; and whether
    // that seat held an agent.
    subjectSeat: number;
    agent: boolean;
    initial: string;
    // The game and its levels; a Ramsch says how often its skat was pushed, and a Ramsch with no push has none.
    line: string | null;
    value: string;
    gain: string;
    lost: boolean;
    // The declared game, which orders the sheet's hands and, for Null, decides by no card points so that its sheet draws no
    // points bar; a Ramsch has none.
    game: Game | null;
};

const PLAIN_LEVELS = new Set(["spiel", "hand", "ouvert"]);

function signed(score: number): string {
    return score < 0 ? withMinus(score) : `+${String(score)}`;
}

function nameOrNobody(name: string | null): string {
    return name ?? words["table.seriesNameless"];
}

function declaredRow(entry: Extract<SeriesEntry, { kind: "declared" }>): GameRow {
    const name = nameOrNobody(entry.declarer_name);
    const levels = entry.levels.filter((level) => !PLAIN_LEVELS.has(level)).map((level) => levelWord(level, entry));
    return {
        number: entry.number,
        name,
        subjectSeat: entry.declarer_seat,
        agent: entry.declarer_kind === "agent",
        initial: name.slice(0, 1),
        line: [gameLabel(entry).name, ...levels].join(", "),
        value: String(entry.settled_value),
        gain: signed(entry.score),
        lost: entry.score < 0,
        game: entry.game,
    };
}

// A Ramsch has no declarer: its row names the seats the answer says lost, or whoever swept it, and what it cost or gained.
function ramschRow(entry: Extract<SeriesEntry, { kind: "ramsch" }>): GameRow {
    const subjectSeats = entry.durchmarsch_seat === null ? entry.loser_seats : [entry.durchmarsch_seat];
    const score = (entry.seats[(subjectSeats[0] as number) - 1] as { score: number }).score;
    const subjects = subjectSeats.map((seat) => nameOrNobody(entry.seats[seat - 1]?.name ?? null));
    return {
        number: entry.number,
        name: words["table.seriesRamschOf"]({ name: listFormat.format(subjects) }),
        subjectSeat: subjectSeats[0] as number,
        agent: entry.seats[(subjectSeats[0] as number) - 1]?.kind === "agent",
        initial: (subjects[0] as string).slice(0, 1),
        line: entry.pushes === 0 ? null : words["table.seriesPushed"]({ count: entry.pushes }),
        value: "",
        gain: signed(score),
        lost: score < 0,
        game: null,
    };
}

// The newest game on top; a passed-in hand has no row because the server lists none.
export function gameRows(entries: readonly SeriesEntry[]): GameRow[] {
    return entries.map((entry) => (entry.kind === "declared" ? declaredRow(entry) : ramschRow(entry))).reverse();
}
