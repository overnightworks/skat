import type {
    Announcement,
    Auction,
    AuctionWord,
    Chair,
    Declaring,
    GiveUp,
    Kontra,
    OpenHand,
    Playing,
    Position,
    SeatedCard,
    Shortening,
    Table,
} from "../routes/(start)/tables.ts";
import { auctionWith, BARE_TABLE_FIELDS } from "./table.fixtures.ts";

export const FOREHAND = 1;
export const MIDDLEHAND = 2;
export const REARHAND = 3;

export const EVERY_HAND_DEALT: [number, number, number] = [10, 10, 10];

// The auction after the words `said` in this order: its words are each chair's latest.
export function auction(said: AuctionWord[] = []): Auction {
    const latest = new Map(said.map((word) => [word.seat, word]));
    return auctionWith({ words: [...latest.values()], steps: said });
}

export function declaringAt(stage: Declaring["stage"]): Declaring {
    return { declarer_seat: MIDDLEHAND, stage, declaration: null, open_cards: [] };
}

const POSITIONS: Record<number, Position> = { 1: "forehand", 2: "middlehand", 3: "rearhand" };

export function chairsWithCards(cards: [number, number, number]): Chair[] {
    return [FOREHAND, MIDDLEHAND, REARHAND].map((seat, index) => ({
        seat,
        occupant_name: `player ${String(seat)}`,
        occupant_kind: "person",
        is_mine: false,
        is_away: false,
        ready: false,
        total: null,
        hand: { position: POSITIONS[seat] as Position, card_count: cards[index] as number },
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
    }));
}

// The table with the nudges `seat` has had at its version; `byName` is read in the nudged seat's own answer only.
export function nudged(source: Table, seat: number, nudges: number, byName: string | null = null): Table {
    return {
        ...source,
        chairs: source.chairs.map((chair) =>
            chair.seat === seat ? { ...chair, nudge: { nudges, may_nudge: false, by_name: byName } } : chair,
        ),
    };
}

export function playing(changes: Partial<Playing>): Playing {
    return {
        turn_seat: FOREHAND,
        current_trick: [],
        last_trick: null,
        taken: [
            { seat: 1, tricks: 0 },
            { seat: 2, tricks: 0 },
            { seat: 3, tricks: 0 },
        ],
        legal_cards: [],
        running_points: null,
        give_up: null,
        shortening: null,
        shortening_refused_seat: null,
        open_play_seat: null,
        answerer_seats: [],
        open_hands: [],
        kontra: null,
        demanded: "none",
        ...changes,
    };
}

// A Kontra record with no word said and none offered; `changes` are what a case is about.
export function kontraWith(changes: Partial<Kontra> = {}): Kontra {
    return {
        said: [],
        factor: 1,
        my_word: null,
        first_card_waits_on: [],
        first_card_declined: [],
        my_word_answered: false,
        ...changes,
    };
}

// A table of one hand: `current` and `last` are the playing state, `cards` the cards each chair still holds.
export function table(
    version: number,
    cards: [number, number, number],
    changes: {
        declaring?: Declaring | null;
        current?: SeatedCard[];
        last?: Playing["last_trick"];
        giveUp?: GiveUp | null;
        shortening?: Shortening | null;
        refusedBy?: number | null;
        openPlayBy?: number | null;
        openHands?: OpenHand[];
        spoken?: AuctionWord[];
        kontra?: Kontra | null;
        demanded?: Announcement;
        answerers?: number[];
    } = {},
): Table {
    const hasPlaying = changes.current !== undefined || changes.last !== undefined || changes.kontra !== undefined;
    return {
        id: "a".repeat(32),
        version,
        chairs: chairsWithCards(cards),
        watchers: 0,
        reactions: [],
        hand: {
            dealer_seat: REARHAND,
            own_cards: [],
            from_skat: [],
            skat_count: 2,
            waiting_seat: null,
            abort: null,
            abortable: false,
            ramsch: false,
            pushing: null,
            pushes: 0,
            push_factor: 1,
            auction: auction(changes.spoken),
            declaring: changes.declaring === undefined ? declaringAt("picked") : changes.declaring,
            playing: hasPlaying
                ? playing({
                      current_trick: changes.current ?? [],
                      last_trick: changes.last ?? null,
                      give_up: changes.giveUp ?? null,
                      shortening: changes.shortening ?? null,
                      shortening_refused_seat: changes.refusedBy ?? null,
                      open_play_seat: changes.openPlayBy ?? null,
                      open_hands: changes.openHands ?? [],
                      kontra: changes.kontra ?? null,
                      demanded: changes.demanded ?? "none",
                      answerer_seats: changes.answerers ?? [],
                  })
                : null,
        },
        ...BARE_TABLE_FIELDS,
    };
}
