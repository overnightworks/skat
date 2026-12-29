import { auctionWith, chairs, tableWith } from "#lib/table.fixtures.ts";
import type { Card, Hand, Options, Pushing, Stage, Table } from "../routes/(start)/tables.ts";

type GrandHand = NonNullable<NonNullable<NonNullable<Options["ramsch"]>["pushing"]>["grand_hand"]>;

export const FOREHAND = 1;
export const MIDDLEHAND = 2;
export const WATCHER = 0;
export const CLUBS_JACK: Card = { suit: "kreuz", rank: "jack" };
export const CLUBS_SEVEN: Card = { suit: "kreuz", rank: "seven" };

function ramschWith(grandHand: GrandHand | null): Options["ramsch"] {
    return grandHand === null
        ? null
        : {
              occasion: "passed-in",
              scoring: "points",
              jungfrau: "doubles-loser",
              durchmarsch: "wins-120",
              pushing: { rule: "jacks-stay", grand_hand: grandHand },
          };
}

export function table(
    mine: number,
    stage: Stage,
    changes: Partial<Hand> = {},
    grandHand: GrandHand | null = null,
): Table {
    const pushing: Pushing = {
        turn_seat: FOREHAND,
        stage,
        moves: [],
        factor: 1,
        put_back_cards: stage === "discarding" ? [CLUBS_SEVEN] : [],
    };
    return tableWith({
        chairs: chairs(mine),
        options: {
            show_running_points: false,
            kontra: null,
            bock: null,
            ramsch: ramschWith(grandHand),
            give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
        },
        hand: {
            dealer_seat: 3,
            own_cards: [],
            from_skat: [],
            skat_count: 2,
            waiting_seat: null,
            abort: null,
            auction: auctionWith(),
            declaring: null,
            playing: null,
            ramsch: true,
            pushing,
            pushes: 0,
            push_factor: 1,
            ...changes,
        },
    });
}
