import { auctionWith, BARE_TABLE_FIELDS } from "#lib/table.fixtures.ts";
import type { Chair, GiveUp, OpenHand, Playing, Shortening, Table, Word } from "../routes/(start)/tables.ts";

export const DECLARER = 2;
export const FIRST_OPPONENT = 1;
export const SECOND_OPPONENT = 3;
export const WATCHER = 0;

function chairs(mine: number): Chair[] {
    return [1, 2, 3].map((seat) => ({
        seat,
        occupant_name: `player ${String(seat)}`,
        occupant_kind: "person",
        is_mine: seat === mine,
        is_away: false,
        ready: false,
        total: null,
        hand: { position: "forehand", card_count: 9 },
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
    }));
}

type TableChanges = {
    waiting?: number;
    ramsch?: boolean;
    kontraWord?: Word;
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
        kontra: changes.kontraWord
            ? {
                  said: [],
                  factor: 1,
                  my_word: changes.kontraWord,
                  first_card_waits_on: changes.owedBy === undefined ? [] : [changes.owedBy],
                  first_card_declined: [],
                  my_word_answered: false,
              }
            : null,
        demanded: "none",
    };
}

// A declared game in play at which `request` stands, seen by the chair `mine` (0 is a watcher's).
export function tableWith(mine: number, request: GiveUp | null, changes: TableChanges = {}): Table {
    return {
        id: "a".repeat(32),
        version: 7,
        chairs: chairs(mine),
        watchers: 0,
        ...BARE_TABLE_FIELDS,
        reactions: [],
        offers: changes.offers ?? [],
        hand: {
            dealer_seat: 3,
            own_cards: [],
            from_skat: [],
            skat_count: 2,
            waiting_seat: changes.waiting ?? null,
            abort: null,
            abortable: changes.waiting !== undefined,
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
    };
}
