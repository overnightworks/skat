import { describe, expect, it } from "vitest";
import { abortView } from "#lib/abort.ts";
import { words } from "#lib/words.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import type { Chair, Table } from "../routes/(start)/tables.ts";

const WATCHER = 0;

// Seats 1 to 3 hold players 1 to 3; the `open` seat is free.
function chairs(mine: number, open: number | null): Chair[] {
    return [1, 2, 3].map((seat) => ({
        seat,
        occupant_name: seat === open ? null : `player ${String(seat)}`,
        occupant_kind: "person",
        is_mine: seat === mine,
        is_away: false,
        ready: false,
        total: null,
        hand: seat === open ? null : { position: "forehand", card_count: 9 },
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
    }));
}

// A running hand seen by the chair `mine` (0 is a watcher's), with the chair `open` free and the seats `yes` voted.
function tableWith(mine: number, open: number | null, yes: number[] | null, offers: Table["offers"] = []): Table {
    return {
        id: "a".repeat(32),
        version: 7,
        chairs: chairs(mine, open),
        watchers: 0,
        result: null,
        passed_in: null,
        series: null,
        series_number: 1,
        aborted: null,
        options: null,
        style: null,
        bock: null,
        ended: null,
        reactions: [],
        offers,
        hand: {
            dealer_seat: 3,
            own_cards: [],
            from_skat: [],
            skat_count: 2,
            waiting_seat: open,
            abort: yes,
            abortable: open !== null,
            ramsch: false,
            pushing: null,
            pushes: 0,
            push_factor: 1,
            auction: auctionWith(),
            declaring: null,
            playing: null,
        },
    };
}

describe("the vote to abort a hand with an open chair", () => {
    it.each([
        { offers: ["agree-to-abort-hand"], offered: true },
        { offers: ["give-up"], offered: false },
    ] as const)("offers the first yes while no vote stands as the table offers $offers", ({ offers, offered }) => {
        expect(abortView(tableWith(1, 2, null, [...offers]))).toEqual({ offered, ask: null, marks: new Map() });
    });

    it("offers nothing to a table between hands", () => {
        const table = { ...tableWith(1, 2, null), hand: null };

        expect(abortView(table)).toEqual({ offered: false, ask: null, marks: new Map() });
    });

    it("asks the other seated chair with the proposer's face and the two answers", () => {
        const view = abortView(tableWith(3, 2, [1]));

        expect(view).toEqual({
            offered: false,
            ask: {
                text: words["table.wantsToAbort"]({ name: "player 1" }),
                faces: [{ seat: 1, name: "player 1", initial: "p" }],
                waits: false,
                buttons: [
                    { answer: "agree", word: words["table.abort"], icon: "check", primary: true },
                    { answer: "refuse", word: words["table.abortWait"], icon: "cross", primary: false },
                ],
            },
            marks: new Map(),
        });
    });

    it("tells the proposer whom it waits for, takes the key and the answers away and marks that chair", () => {
        const view = abortView(tableWith(1, 2, [1]));

        expect(view).toEqual({
            offered: false,
            ask: {
                text: words["table.waitingFor"]({ names: "player 3" }),
                faces: [{ seat: 3, name: "player 3", initial: "p" }],
                waits: true,
                buttons: [],
            },
            marks: new Map([[3, "unanswered"]]),
        });
    });

    it("shows a watcher the proposal with no answers and no marks", () => {
        const view = abortView(tableWith(WATCHER, 2, [1]));

        expect(view.ask?.text).toBe(words["table.wantsToAbort"]({ name: "player 1" }));
        expect(view.ask?.buttons).toEqual([]);
        expect(view.marks).toEqual(new Map());
    });
});
