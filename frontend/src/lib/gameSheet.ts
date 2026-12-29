import { inDisplayOrder } from "#lib/handOrder.ts";
import type { SideNames } from "#lib/playView.ts";
import { nameOrNobody } from "#lib/series.ts";
import { CHAIRS_PER_TABLE, TRICKS_IN_A_GAME } from "#lib/wire.ts";
import { listFormat, words } from "#lib/words.ts";
import type { Card, CardState, Game, GameEnding, GameSheet, Sides } from "../routes/(start)/tables.ts";

// `typed` is false where no name was stored and skat's own word stands for the seat.
export type SheetSeat = { seat: number; name: string; typed: boolean; initial: string };
export type SheetHand = { seat: SheetSeat; cards: { card: Card; state: CardState }[] };
export type SheetTrick = {
    number: number;
    // From the lead on, each with the seat that played it.
    cards: { card: Card; by: SheetSeat }[];
    taker: SheetSeat | null;
    // The card points of a trick that was taken; an interrupted trick has none.
    points: string | null;
    // Whose colour the trick stands in: the declarer's tricks stand apart from the opponents'.
    side: "declarer" | "opponents" | "none";
};
export type SheetEnd = { label: string; by: SheetSeat | null };
export type SheetCount =
    | { kind: "declared"; declarer: SheetSeat; sides: SideNames; points: Sides }
    | { kind: "ramsch"; seats: { seat: SheetSeat; points: number; most: boolean }[] };
export type SheetCards = {
    skat: Card[];
    // The skat as it lay when a Schieberamsch's play began, empty when it lay as dealt.
    laidSkat: Card[];
    // A Ramsch's skat counted for these seats.
    skatTakers: SheetSeat[];
    // The card points of the skat, as the server counted them.
    skatPoints: string;
    putAway: { by: SheetSeat; cards: Card[] }[];
    hands: SheetHand[];
    tricks: SheetTrick[];
};
export type GameSheetView = {
    seats: SheetSeat[];
    count: SheetCount;
    cards: SheetCards | null;
    end: SheetEnd | null;
};

const ENDING_WORDS: Partial<Record<GameEnding, string>> = {
    "given-up": words["result.givenUp"],
    "thrown-down": words["table.sheetThrownDown"],
    shortened: words["table.sheetShortened"],
    "played-open": words["table.sheetPlayedOpen"],
};

function cardKey(card: Card): string {
    return `${card.suit}-${card.rank}`;
}

// The page draws what the server sent: each seat as the game named it, each trick by the server's taker and points.
export function gameSheetView(sheet: GameSheet, game: Game | null): GameSheetView {
    const seats = Array.from({ length: CHAIRS_PER_TABLE }, (_, index): SheetSeat => {
        const seat = index + 1;
        const stored = sheet.seat_names[index] ?? null;
        const name = nameOrNobody(stored);
        return { seat, name, typed: stored !== null, initial: name.slice(0, 1) };
    });
    const seatOf = (seat: number): SheetSeat => seats[seat - 1] as SheetSeat;
    const cards = sheet.cards;
    const count = sheet.count;
    if (count.kind === "ramsch") {
        return {
            seats,
            count: {
                kind: "ramsch",
                seats: seats.map((seat) => ({
                    seat,
                    points: count.seat_points[seat.seat - 1] as number,
                    most: count.loser_seats.includes(seat.seat),
                })),
            },
            cards: cards === null ? null : cardsView(cards, seatOf, null, game),
            end:
                count.durchmarsch_seat === null
                    ? null
                    : { label: words["table.sheetDurchmarsch"], by: seatOf(count.durchmarsch_seat) },
        };
    }
    const opponents = seats.filter((seat) => seat.seat !== count.declarer_seat);
    const ending = cards === null ? null : endingLabel(count.ending, cards.tricks.length);
    return {
        seats,
        count: {
            kind: "declared",
            declarer: seatOf(count.declarer_seat),
            sides: {
                declarer: seatOf(count.declarer_seat).name,
                declarerTyped: seatOf(count.declarer_seat).typed,
                opponents: listFormat.format(opponents.map((seat) => seat.name)),
                opponentsTyped: opponents.every((seat) => seat.typed),
            },
            points: { declarer: count.declarer_points, opponents: count.opponents_points },
        },
        cards: cards === null ? null : cardsView(cards, seatOf, count.declarer_seat, game),
        end:
            ending === null
                ? null
                : { label: ending, by: count.ended_by_seat === null ? null : seatOf(count.ended_by_seat) },
    };
}

// A named ending speaks for itself; an unnamed one only shows when the game stopped before its tenth trick.
function endingLabel(ending: GameEnding, tricksPlayed: number): string | null {
    const named = ENDING_WORDS[ending];
    if (named !== undefined) return named;
    return endedBeforeTheTenthTrick(tricksPlayed) ? words["table.sheetDecided"] : null;
}

// A game whose sheet holds fewer tricks than a game has ended before its tenth; played out, its last trick decided it.
function endedBeforeTheTenthTrick(tricksPlayed: number): boolean {
    return tricksPlayed < TRICKS_IN_A_GAME;
}

/** The trick that decided a game before its tenth, as the sheet draws it, or null for a game played to its last trick. */
export function earlyDecidingTrick(sheet: GameSheet | null): SheetTrick | null {
    const tricks = sheet === null ? [] : (gameSheetView(sheet, null).cards?.tricks ?? []);
    const last = tricks.at(-1);
    return endedBeforeTheTenthTrick(tricks.length) && last?.taker != null ? last : null;
}

// Whether the sheet has an eleventh row, the end line after ten tricks: a wide sheet lays its tricks in two columns of
// five rows as the scenes draw them and gives such a sheet a sixth row, so that the end line opens no third column.
export function hasEleventhRow(view: GameSheetView): boolean {
    return (view.cards?.tricks.length ?? 0) + (view.end === null ? 0 : 1) > TRICKS_IN_A_GAME;
}

function sideOf(takerSeat: number | null, declarerSeat: number | null): SheetTrick["side"] {
    if (takerSeat === null || declarerSeat === null) {
        return "none";
    }
    return takerSeat === declarerSeat ? "declarer" : "opponents";
}

function cardsView(
    cards: NonNullable<GameSheet["cards"]>,
    seatOf: (seat: number) => SheetSeat,
    declarerSeat: number | null,
    game: Game | null,
): SheetCards {
    const putBy = [...new Set(cards.put_away.map((put) => put.seat))];
    return {
        skat: cards.skat,
        laidSkat: cards.laid_skat,
        skatTakers: cards.skat_takers.map(seatOf),
        skatPoints: String(cards.skat_points),
        putAway: putBy.map((seat) => ({
            by: seatOf(seat),
            cards: cards.put_away.filter((put) => put.seat === seat).map((put) => put.card),
        })),
        hands: cards.hands.map((hand) => {
            const states = new Map(hand.cards.map((each) => [cardKey(each.card), each.state]));
            return {
                seat: seatOf(hand.seat),
                cards: inDisplayOrder(
                    hand.cards.map((each) => each.card),
                    game,
                ).map((card) => ({
                    card,
                    state: states.get(cardKey(card)) as CardState,
                })),
            };
        }),
        tricks: cards.tricks.map((trick) => ({
            number: trick.number,
            cards: trick.cards.map((each) => ({ card: each.card, by: seatOf(each.seat) })),
            taker: trick.taker_seat === null ? null : seatOf(trick.taker_seat),
            points: trick.points === null ? null : String(trick.points),
            side: sideOf(trick.taker_seat, declarerSeat),
        })),
    };
}
