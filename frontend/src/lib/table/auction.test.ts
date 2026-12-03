import { describe, expect, it } from "vitest";
import { FOREHAND, MIDDLEHAND, REARHAND, table } from "#lib/cues.fixtures.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Auction, AuctionWord, Hand, Table } from "../../routes/(start)/tables.ts";
import { auctionOf, chairAuction } from "./auction.ts";
import { chairScenes } from "./chairs.ts";
import type { ChairScene } from "./scene.ts";

const BID_18: AuctionWord = { seat: MIDDLEHAND, action: "bid", value: 18 };
const HOLD_18: AuctionWord = { seat: FOREHAND, action: "hold", value: 18 };
const PASS_OF = (seat: number): AuctionWord => ({ seat, action: "pass", value: null });

// A hand in its auction, viewed by the chair at `viewer`, if any.
function inAuction(changes: Partial<Auction>, viewer?: number): Table {
    const dealt = table(1, [10, 10, 10], { declaring: null });
    const hand = dealt.hand as Hand;
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === viewer })),
        hand: {
            ...hand,
            auction: auctionWith({ awaiting: "bid", turn_seat: MIDDLEHAND, facing_seat: FOREHAND, ...changes }),
        },
    };
}

// The scene of the chair at `seat`, which the drawing order puts anywhere.
function chairAt(source: Table, seat: number): ChairScene {
    return chairScenes(source).find((chair) => chair.seat === seat) as ChairScene;
}

const STANDING_18 = {
    standing: 18,
    awaiting: "answer",
    turn_seat: FOREHAND,
    facing_seat: MIDDLEHAND,
    steps: [BID_18],
} as const satisfies Partial<Auction>;

describe("what a chair says of the auction", () => {
    it("is its last word, told in its name, and „du sagst“ for the viewer's own chair", () => {
        const running = inAuction({ ...STANDING_18, steps: [BID_18, HOLD_18] }, MIDDLEHAND);

        const fore = chairAt(running, FOREHAND);
        const middle = chairAt(running, MIDDLEHAND);

        expect(fore.auction.word).toBe(words["bid.hold"]);
        expect(fore.name).toContain(words["table.chairSays"]({ name: "player 1", word: words["bid.hold"] }));
        expect(middle.auction.word).toBe("18");
        expect(middle.name).toContain(words["table.chairSaysYou"]({ word: "18" }));
    });

    it("is out for a chair that passed, with „Weg“ in its bubble only while it is the table's latest word", () => {
        const latest = inAuction({ turn_seat: REARHAND, steps: [PASS_OF(MIDDLEHAND)] });
        const later = inAuction({
            turn_seat: FOREHAND,
            steps: [PASS_OF(MIDDLEHAND), { seat: REARHAND, action: "bid", value: 18 }],
        });

        expect(chairAuction(latest, MIDDLEHAND)).toMatchObject({ word: words["bid.pass"], out: true });
        expect(chairAuction(later, MIDDLEHAND)).toMatchObject({ word: null, out: true });
        expect(chairAt(later, MIDDLEHAND).name).toContain(words["table.pass"]);
    });

    it("waits for the viewer on the chair he answers, and says so in its name", () => {
        const running = inAuction(STANDING_18, FOREHAND);

        expect(chairAuction(running, MIDDLEHAND).waits).toBe(true);
        expect(chairAt(running, MIDDLEHAND).name).toContain(words["table.waitsForYou"]);
    });

    it("is nothing once the game is being declared", () => {
        const declaring = {
            ...inAuction(STANDING_18),
            hand: {
                ...(inAuction(STANDING_18).hand as Hand),
                declaring: table(1, [10, 10, 10]).hand?.declaring ?? null,
            },
        };

        expect(chairAuction(declaring, MIDDLEHAND)).toEqual({ word: null, out: false, waits: false, gives: false });
    });

    it("is out on every chair of a hand passed in, and the chair that gives next gives", () => {
        const passedIn: Table = { ...inAuction({}), hand: null, passed_in: { next_dealer_seat: MIDDLEHAND } };

        expect([FOREHAND, MIDDLEHAND, REARHAND].map((seat) => chairAuction(passedIn, seat))).toEqual([
            { word: null, out: true, waits: false, gives: false },
            { word: null, out: true, waits: false, gives: true },
            { word: null, out: true, waits: false, gives: false },
        ]);
        expect(chairAt(passedIn, MIDDLEHAND).name).toContain(words["table.dealer"]);
    });
});

describe("the auction of the table", () => {
    it("stands on the value that stands with who said it, „von dir“ for the viewer, and the duel as a sentence", () => {
        const seenByOther = auctionOf(inAuction(STANDING_18, REARHAND));
        const seenByBidder = auctionOf(inAuction(STANDING_18, MIDDLEHAND));

        expect(seenByOther).toMatchObject({
            running: true,
            standing: { value: 18, by: words["table.standingBy"]({ name: "player 2" }) },
            duel: words["table.duel"]({ bidder: "player 2", listener: "player 1" }),
            plaque: null,
        });
        expect(seenByBidder.standing?.by).toBe(words["table.standingByYou"]);
        expect(seenByBidder.duel).toBe(words["table.duel"]({ bidder: words["table.sideYou"], listener: "player 1" }));
    });

    it("names a chair freed after it spoke by its free seat in the standing value and the duel", () => {
        const running = inAuction(STANDING_18, REARHAND);
        const freed = {
            ...running,
            chairs: running.chairs.map((chair) =>
                chair.seat === MIDDLEHAND || chair.seat === FOREHAND ? { ...chair, occupant_name: null } : chair,
            ),
        } satisfies Table;
        const free = words["table.seatFree"];

        expect(auctionOf(freed)).toMatchObject({
            standing: { by: words["table.standingBy"]({ name: free }) },
            duel: words["table.duel"]({ bidder: free, listener: free }),
        });
    });

    it("has no value before the first bid", () => {
        expect(auctionOf(inAuction({}))).toMatchObject({ running: true, standing: null });
    });

    it.each([
        {
            name: "tells a hand passed in and who gives next",
            table: { ...inAuction({}), hand: null, passed_in: { next_dealer_seat: MIDDLEHAND } } satisfies Table,
            plaque: {
                kind: "passed-in",
                text: words["table.passedIn"],
                line: words["table.gives"]({ name: "player 2" }),
            },
        },
        {
            name: "tells that no player gives while one is away",
            table: {
                ...inAuction({}),
                hand: null,
                passed_in: { next_dealer_seat: MIDDLEHAND },
                chairs: inAuction({}).chairs.map((chair) => ({ ...chair, is_away: chair.seat === REARHAND })),
            } satisfies Table,
            plaque: { kind: "passed-in", text: words["table.passedIn"], line: null },
        },
        {
            name: "tells the abort between hands",
            table: { ...inAuction({}), hand: null, aborted: { next_dealer_seat: MIDDLEHAND } } satisfies Table,
            plaque: { kind: "aborted", text: words["table.aborted"], line: null },
        },
        {
            name: "waits for players between hands",
            table: { ...inAuction({}), hand: null } satisfies Table,
            plaque: { kind: "waiting", text: words["table.waitingForPlayers"], line: null },
        },
        {
            name: "waits for a sitter while the hand has an open chair",
            table: {
                ...inAuction({}),
                hand: { ...(inAuction({}).hand as Hand), waiting_seat: REARHAND },
            } satisfies Table,
            plaque: { kind: "waiting", text: words["table.bidding"], line: words["table.waitingForPlayers"] },
        },
        {
            name: "waits for the away player on turn",
            table: {
                ...inAuction({}),
                chairs: inAuction({}).chairs.map((chair) => ({ ...chair, is_away: chair.seat === MIDDLEHAND })),
            } satisfies Table,
            plaque: { kind: "waiting", text: words["table.waitingFor"]({ names: "player 2" }), line: null },
        },
    ])("$name in place of the running auction", ({ table: waiting, plaque }) => {
        expect(auctionOf(waiting)).toMatchObject({ running: false, standing: null, duel: null, plaque });
    });

    it("stands nowhere once the auction is over", () => {
        const over = inAuction({ awaiting: null, turn_seat: null, facing_seat: null });

        expect(auctionOf(over)).toMatchObject({ running: false, standing: null, duel: null, plaque: null });
    });
});
