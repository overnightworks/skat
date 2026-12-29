import { auctionWith, chairs, tableWith as bareTableWith } from "#lib/table.fixtures.ts";
import type { GiveUp, OpenHand, Playing, Shortening, Table } from "../routes/(start)/tables.ts";

export const DECLARER = 2;
export const FIRST_OPPONENT = 1;
export const SECOND_OPPONENT = 3;
export const WATCHER = 0;

type TableChanges = {
    waiting?: number;
    ramsch?: boolean;
    grandHandInRamsch?: boolean;
    owedBy?: number;
    shortening?: Shortening;
    refusedBy?: number;
    openPlayBy?: number;
    openHands?: OpenHand[];
    answerers?: number[];
    offers?: Table["offers"];
};

// The seats the server names as answering the standing request: the opponents answer the declarer's, the partner an
// opponent's give-up, the declarer an opponent's offer and an opponent's wrong open play.
function answerersOf(request: GiveUp | null, changes: TableChanges): number[] {
    if (changes.answerers !== undefined) return changes.answerers;
    if (changes.openPlayBy !== undefined || request?.refusal_demands) return [DECLARER];
    const askingSeat = request?.asking_seat ?? changes.shortening?.asking_seat;
    if (askingSeat === undefined) return [];
    return [1, 2, 3].filter((seat) => seat !== DECLARER && (askingSeat === DECLARER || seat !== askingSeat));
}

function playingWith(request: GiveUp | null, changes: TableChanges): Playing {
    return {
        turn_seat: 1,
        current_trick: [],
        last_trick: null,
        taken: [
            { seat: 1, tricks: 0 },
            { seat: 2, tricks: 0 },
            { seat: 3, tricks: 0 },
        ],
        legal_cards: [],
        running_points: null,
        give_up: request,
        shortening: changes.shortening ?? null,
        shortening_refused_seat: changes.refusedBy ?? null,
        open_play_seat: changes.openPlayBy ?? null,
        answerer_seats: answerersOf(request, changes),
        open_hands: changes.openHands ?? [],
        kontra:
            changes.owedBy === undefined
                ? null
                : {
                      said: [],
                      factor: 1,
                      my_word: "kontra",
                      first_card_waits_on: [changes.owedBy],
                      first_card_declined: [],
                      my_word_answered: false,
                  },
        demanded: "none",
    };
}

// A declared game in play at which `request` stands, seen by the chair `mine` (0 is a watcher's).
export function tableWith(mine: number, request: GiveUp | null, changes: TableChanges = {}): Table {
    return bareTableWith({
        version: 7,
        chairs: chairs(mine).map((chair) => ({ ...chair, hand: { position: "forehand", card_count: 9 } })),
        offers: changes.offers ?? [],
        hand: {
            dealer_seat: 3,
            own_cards: [],
            from_skat: [],
            skat_count: 2,
            waiting_seat: changes.waiting ?? null,
            abort: null,
            ramsch: changes.ramsch === true || changes.grandHandInRamsch === true,
            pushing: null,
            pushes: 0,
            push_factor: 1,
            auction: auctionWith(),
            declaring:
                changes.ramsch === true
                    ? null
                    : {
                          declarer_seat: DECLARER,
                          stage: "declared",
                          declaration: { game: "kreuz", hand: false, ouvert: false, announcement: "none" },
                          open_cards: [],
                      },
            playing: playingWith(request, changes),
        },
    });
}
