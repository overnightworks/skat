import { describe, expect, it } from "vitest";
import { DECLARER, FIRST_OPPONENT, SECOND_OPPONENT, WATCHER, tableWith } from "#lib/giveUp.fixtures.ts";
import { seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import type { GiveUp, Hand, Table } from "../../routes/(start)/tables.ts";
import { cardsHeld, chairMarks, gameRows, requestScene } from "./request.ts";

const DECLARER_ASKS: GiveUp = { asking_seat: DECLARER, declined_seat: null, refusal_demands: null };
const OPPONENT_ASKS: GiveUp = { asking_seat: FIRST_OPPONENT, declined_seat: null, refusal_demands: null };

// A running table in which the first card still waits on `owedBy` and `declined` said no.
function firstCardWaiting(declined: number[]): Table {
    const base = tableWith(DECLARER, null, { kontraWord: "kontra", owedBy: SECOND_OPPONENT });
    const hand = base.hand as Hand;
    const playing = hand.playing as NonNullable<Hand["playing"]>;
    const kontra = playing.kontra as NonNullable<typeof playing.kontra>;
    return {
        ...base,
        hand: { ...hand, playing: { ...playing, kontra: { ...kontra, first_card_declined: declined } } },
    };
}

describe("requestScene", () => {
    it("is none while no request stands", () => {
        expect(requestScene(tableWith(DECLARER, null), null)).toBeNull();
    });

    it("asks as a give-up that every viewer reads, busy once a step was sent from this version", () => {
        const table = tableWith(FIRST_OPPONENT, DECLARER_ASKS);

        expect(requestScene(table, null)).toMatchObject({ kind: "give-up", busy: false });
        expect(requestScene(table, table.version)).toMatchObject({ kind: "give-up", busy: true });
    });

    it("puts a standing vote to abort before a give-up", () => {
        const table = tableWith(FIRST_OPPONENT, DECLARER_ASKS);
        const voting: Table = { ...table, hand: { ...(table.hand as Hand), abort: [SECOND_OPPONENT] } };

        expect(requestScene(voting, null)).toMatchObject({ kind: "abort" });
    });
});

describe("the proposal to end the series", () => {
    const PROPOSAL = { proposer_seat: 1, agreed_seats: [1], answer_by: "2026-11-19T12:01:00Z" };
    const proposed = (viewer: number) => tableBetweenGames(viewer, seriesAt({ end_proposal: PROPOSAL }));

    it("asks the other two as a request, busy once a step was sent from this version", () => {
        const table = proposed(2);

        expect(requestScene(table, null)).toMatchObject({ kind: "series-end", busy: false });
        expect(requestScene(table, table.version)).toMatchObject({ kind: "series-end", busy: true });
    });

    it("waits for the others by name at the proposer's page", () => {
        expect(requestScene(proposed(1), null)).toMatchObject({ kind: "series-end", ask: { waits: true } });
    });

    it("marks every chair with its answer, and the refuser with its cross after a no", () => {
        expect([2, 3].map((seat) => chairMarks(proposed(2), seat))).toEqual([["unanswered"], ["unanswered"]]);
        expect(chairMarks(tableBetweenGames(1, seriesAt({ end_refused_seats: [2] })), 2)).toEqual(["declined"]);
    });

    it("offers the row between two games and to no watcher", () => {
        const between = (viewer: number) => gameRows(tableBetweenGames(viewer, seriesAt()), null).endSeries;

        expect([between(1), between(WATCHER)]).toEqual([true, false]);
    });
});

describe("gameRows", () => {
    it.each([
        { viewer: DECLARER, rows: { shorten: true, playOpen: false, giveUp: true, abort: false } },
        { viewer: FIRST_OPPONENT, rows: { shorten: false, playOpen: true, giveUp: true, abort: false } },
        { viewer: WATCHER, rows: { shorten: false, playOpen: false, giveUp: false, abort: false } },
    ])("offers the rows the table's rules give viewer $viewer", ({ viewer, rows }) => {
        expect(gameRows(tableWith(viewer, null), null)).toMatchObject(rows);
    });

    it("offers no shortening or open play while a request stands", () => {
        expect(gameRows(tableWith(DECLARER, DECLARER_ASKS), null)).toMatchObject({ shorten: false, playOpen: false });
    });

    it("offers the abort to a seated viewer while a chair is open", () => {
        const table = tableWith(DECLARER, null, { waiting: SECOND_OPPONENT });

        expect(gameRows(table, null)).toMatchObject({ abort: true });
    });

    it("is busy while a step sent from the table's version is under way and tells that version", () => {
        const table = tableWith(DECLARER, null);

        expect(gameRows(table, table.version)).toMatchObject({ busy: true, version: table.version });
        expect(gameRows(table, table.version - 1)).toMatchObject({ busy: false });
    });
});

describe("chairMarks", () => {
    it("marks the chair that said no to a give-up with a cross", () => {
        const refused: GiveUp = { ...DECLARER_ASKS, declined_seat: SECOND_OPPONENT };

        expect(chairMarks(tableWith(FIRST_OPPONENT, refused), SECOND_OPPONENT)).toEqual(["declined"]);
    });

    it("marks the opponent whose cards lie open with the eye", () => {
        const table = tableWith(DECLARER, null, { openHands: [{ seat: FIRST_OPPONENT, cards: [] }] });

        expect(chairMarks(table, FIRST_OPPONENT)).toEqual(["open"]);
    });

    it("adds the first card's cross after the mark of a request", () => {
        const base = firstCardWaiting([FIRST_OPPONENT]);
        const hand = base.hand as Hand;
        const playing = hand.playing as NonNullable<Hand["playing"]>;
        const open_hands = [{ seat: FIRST_OPPONENT, cards: [] }];
        const table: Table = { ...base, hand: { ...hand, abort: null, playing: { ...playing, open_hands } } };

        expect(chairMarks(table, FIRST_OPPONENT)).toEqual(["open", "declined"]);
        expect(chairMarks(table, SECOND_OPPONENT)).toEqual([]);
    });
});

describe("cardsHeld", () => {
    it("holds every chair's cards while an opponent's give-up stands, and none while the declarer's does", () => {
        expect(cardsHeld(tableWith(DECLARER, OPPONENT_ASKS), DECLARER)).toBe(true);
        expect(cardsHeld(tableWith(DECLARER, DECLARER_ASKS), DECLARER)).toBe(false);
    });

    it("holds the leader's cards while the first card waits on a word", () => {
        const table = firstCardWaiting([]);

        expect(cardsHeld(table, FIRST_OPPONENT)).toBe(true);
        expect(cardsHeld(table, DECLARER)).toBe(false);
    });
});
