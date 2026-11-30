import { cuesBetween, type Cue } from "#lib/cues.ts";
import {
    includesCard,
    type Card,
    type GameSheet,
    type Hand,
    type LastTrick,
    type Playing,
    type SeatedCard,
    type Table,
} from "../routes/(start)/tables.ts";

// The card that ends a hand is not on the table that follows it, which has no hand and only the result; the game sheet
// of the result's game names every trick, so the page draws the last one from it before the result appears. A game
// decided before its tenth trick ends with cards in every hand, so each hand gives up only the cards the trick took
// from it.

/** The table as the page shows it while the last trick rests and sweeps, or null when the sheet has no last trick to draw. */
export function closeHand(previous: Table, next: Table, sheet: GameSheet | null): Table | null {
    return closeTricks(previous, next, sheet).at(-1) ?? null;
}

/**
 * The cues of the tricks `closeTricks` laid: each table brings its own, so a page that is several tricks behind, as
 * when forced cards ended the hand in one update, tells every card and every trick taken.
 */
export function cuesOfClosedTricks(previous: Table, closed: readonly Table[]): Cue[] {
    return closed.flatMap((table, index) => {
        const before = index === 0 ? previous : (closed[index - 1] as Table);
        // The tables of one update share its version, which cues between equal versions do not tell.
        return cuesBetween({ ...before, version: table.version - 1 }, table);
    });
}

const CARDS_IN_A_HAND = 10;

// Every hand holds ten cards at the start, so a seat that has not laid on the felt yet shows how many tricks are done.
function tricksDoneBefore(previous: Table): number {
    const felt = (previous.hand?.playing as Playing).current_trick;
    const waiting = previous.chairs.find(
        (chair) => chair.hand !== null && !felt.some(({ seat }) => seat === chair.seat),
    );
    return CARDS_IN_A_HAND - (waiting?.hand?.card_count ?? CARDS_IN_A_HAND);
}

/** The tables from the trick the page watched to the sheet's last, one for each trick that rests and sweeps; none when the sheet has no last trick to draw. */
export function closeTricks(previous: Table, next: Table, sheet: GameSheet | null): Table[] {
    const tricks = sheet?.cards?.tricks ?? [];
    const last = tricks.at(-1);
    if (last?.taker_seat == null || last.cards.length === 0) return [];
    const first = tricksDoneBefore(previous);
    if (first >= tricks.length) return [];
    return tricks.slice(first).map((_, index) => closeAt(previous, next, tricks, first, first + index));
}

type SheetTricks = NonNullable<GameSheet["cards"]>["tricks"];

function closeAt(previous: Table, next: Table, tricks: SheetTricks, first: number, at: number): Table {
    const hand = previous.hand as Hand;
    const playing = hand.playing as Playing;
    const closed = tricks[at] as SheetTricks[number];
    const trick: LastTrick = {
        cards: closed.cards.map(({ card }) => card),
        leader_seat: (closed.cards[0] as SeatedCard).seat,
        taker_seat: closed.taker_seat as number,
    };
    // The cards of the trick that were on the felt already left their hands with the tables before.
    const laid = tricks
        .slice(first, at + 1)
        .flatMap((each) => each.cards)
        .slice(playing.current_trick.length);
    const laidBy = (seat: number): Card[] => laid.filter((seated) => seated.seat === seat).map(({ card }) => card);
    const ownSeat = previous.chairs.find((chair) => chair.is_mine)?.seat;
    const ownLaid = ownSeat === undefined ? [] : laidBy(ownSeat);
    const keptBy = (seat: number, cards: readonly Card[]): Card[] =>
        cards.filter((card) => !includesCard(laidBy(seat), card));
    return {
        ...previous,
        version: next.version,
        chairs: previous.chairs.map((chair) => ({
            ...chair,
            hand:
                chair.hand === null
                    ? null
                    : { ...chair.hand, card_count: chair.hand.card_count - laidBy(chair.seat).length },
        })),
        hand: {
            ...hand,
            own_cards: hand.own_cards.filter((card) => !includesCard(ownLaid, card)),
            declaring:
                hand.declaring === null
                    ? null
                    : {
                          ...hand.declaring,
                          open_cards: keptBy(hand.declaring.declarer_seat, hand.declaring.open_cards),
                      },
            playing: {
                ...playing,
                open_hands: playing.open_hands.map((open) => ({ ...open, cards: keptBy(open.seat, open.cards) })),
                // No seat is on turn while the closed trick is shown.
                turn_seat: null,
                current_trick: [],
                last_trick: trick,
                taken: playing.taken.map(({ seat }) => ({
                    seat,
                    tricks: tricks.slice(0, at + 1).filter((each) => each.taker_seat === seat).length,
                })),
                legal_cards: [],
            },
        },
    };
}
