import { loadKitWords } from "overnightworks-design/words";
import { describe, expect, it } from "vitest";
import { declaringAt, FOREHAND, MIDDLEHAND, REARHAND, table } from "#lib/cues.fixtures.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { language, words } from "#lib/words.ts";
import type { Auction, AuctionWord, Declaring, Hand, Table } from "../../routes/(start)/tables.ts";
import { auctionOf, chairAuction, declaringPlaqueOf, type BidStrip } from "./auction.ts";
import { chairScenes } from "./chairs.ts";
import { namedSentence } from "./namedSentence.ts";
import type { ChairScene } from "./scene.ts";

const kitWords = await loadKitWords(language);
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
    return chairScenes(source, kitWords).find((chair) => chair.seat === seat) as ChairScene;
}

const BID_WON = 20;

const KONTRA_AND_BOCK: NonNullable<Table["options"]> = {
    show_running_points: false,
    kontra: { sayer: "bidders-only", reach: "up-to-hirsch", deadline: "own-card" },
    ramsch: null,
    bock: { triggers: ["sixty-sixty"], overlap: "append" },
    give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
};

// The table while the declarer at MIDDLEHAND decides at the bid won, viewed by the chair at `viewer`, if any.
function declaringAs(declaring: Declaring | null, viewer?: number, changes: Partial<Hand> = {}): Table {
    const { hand, ...rest } = inAuction({ declared: { seat: MIDDLEHAND, value: BID_WON } }, viewer);
    return { ...rest, hand: { ...(hand as Hand), declaring, ...changes } };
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

    it("is out on the two others at the moment the auction ended, and on none after it", () => {
        const deciding = declaringAs(declaringAt("choosing"));

        expect([FOREHAND, MIDDLEHAND, REARHAND].map((seat) => chairAuction(deciding, seat, true).out)).toEqual([
            true,
            false,
            true,
        ]);
        expect([FOREHAND, MIDDLEHAND, REARHAND].map((seat) => chairAuction(deciding, seat).out)).toEqual([
            false,
            false,
            false,
        ]);
        expect(chairAuction(deciding, FOREHAND, true)).toEqual({ word: null, out: true, waits: false, gives: false });
        expect(chairAt(deciding, FOREHAND).name).not.toContain(words["table.pass"]);
    });

    it("is out on no chair once the game is declared, whatever moment stands", () => {
        const declared = declaringAs(declaringAt("declared"));

        expect(chairAuction(declared, FOREHAND, true).out).toBe(false);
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

    it("holds the viewer's bar back while the page deals the hand, and nothing else of the auction", () => {
        const table = inAuction(STANDING_18, REARHAND);
        const { bid: shown, ...shownBesides } = auctionOf(table);
        const { bid: held, ...heldBesides } = auctionOf(table, true);

        expect(shown.bar).not.toBeNull();
        expect(held).toEqual({ ...shown, bar: null });
        expect(heldBesides).toEqual(shownBesides);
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
                rules: null,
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
            plaque: { kind: "passed-in", text: words["table.passedIn"], line: null, rules: null },
        },
        {
            name: "tells the abort between hands",
            table: { ...inAuction({}), hand: null, aborted: { next_dealer_seat: MIDDLEHAND } } satisfies Table,
            plaque: { kind: "aborted", text: words["table.aborted"], line: null, rules: null },
        },
        {
            name: "waits for players between hands",
            table: {
                ...inAuction({}),
                hand: null,
                options: KONTRA_AND_BOCK,
                bock: { games_left: 2, factor: 2 },
            } satisfies Table,
            plaque: {
                kind: "waiting",
                text: words["table.waitingForPlayers"],
                line: null,
                rules: {
                    chips: [
                        expect.objectContaining({ id: "kontra" }),
                        expect.objectContaining({
                            id: "bock",
                            count: { number: "2", label: words["rules.bockLeft"]({ count: 2 }) },
                        }),
                    ],
                    rows: [expect.objectContaining({ id: "kontra" }), expect.objectContaining({ id: "bock" })],
                },
            },
        },
        {
            name: "waits for players at a table whose options are not known",
            table: { ...inAuction({}), hand: null, options: null } satisfies Table,
            plaque: { kind: "waiting", text: words["table.waitingForPlayers"], line: null, rules: null },
        },
        {
            name: "waits for a sitter while the hand has an open chair",
            table: {
                ...inAuction({}),
                hand: { ...(inAuction({}).hand as Hand), waiting_seat: REARHAND },
            } satisfies Table,
            plaque: {
                kind: "waiting",
                text: words["table.bidding"],
                line: words["table.waitingForPlayers"],
                rules: null,
            },
        },
        {
            name: "waits for the away player on turn",
            table: {
                ...inAuction({}),
                chairs: inAuction({}).chairs.map((chair) => ({ ...chair, is_away: chair.seat === MIDDLEHAND })),
            } satisfies Table,
            plaque: {
                kind: "waiting",
                text: words["table.waitingFor"]({ names: "player 2" }),
                line: null,
                rules: null,
            },
        },
    ])("$name in place of the running auction", ({ table: waiting, plaque }) => {
        expect(auctionOf(waiting)).toMatchObject({ running: false, standing: null, duel: null, plaque });
    });

    it("stands nowhere once the auction is over", () => {
        const over = inAuction({ awaiting: null, turn_seat: null, facing_seat: null });

        expect(auctionOf(over)).toMatchObject({ running: false, standing: null, duel: null, plaque: null });
    });
});

describe("what the bid panel tells of the others", () => {
    const YOU = words["table.sideYou"];
    const BID_TURN = { awaiting: "bid", turn_seat: MIDDLEHAND, facing_seat: FOREHAND } as const;
    type Case = { name: string; viewer: number; auction: Partial<Auction>; strip: BidStrip };

    it.each<Case>([
        {
            name: "names who hears and who waits on his bid turn, the standing value not yet said",
            viewer: MIDDLEHAND,
            auction: BID_TURN,
            strip: {
                says: words["bid.saysYou"]({ name: YOU }),
                hears: words["bid.hears"]({ name: "player 1" }),
                waits: words["bid.waits"]({ name: "player 3" }),
            },
        },
        {
            name: "names the bidder with the value said and who waits on his answer",
            viewer: FOREHAND,
            auction: STANDING_18,
            strip: {
                says: `${words["bid.says"]({ name: "player 2" })} 18`,
                hears: words["bid.hearsYou"]({ name: YOU }),
                waits: words["bid.waits"]({ name: "player 3" }),
            },
        },
        {
            name: "names himself as the one who waits off his turn",
            viewer: REARHAND,
            auction: STANDING_18,
            strip: {
                says: `${words["bid.says"]({ name: "player 2" })} 18`,
                hears: words["bid.hears"]({ name: "player 1" }),
                waits: words["bid.waitsYou"]({ name: YOU }),
            },
        },
        {
            name: "names nobody who waits once only two are left",
            viewer: MIDDLEHAND,
            auction: { ...BID_TURN, steps: [PASS_OF(REARHAND)] },
            strip: {
                says: words["bid.saysYou"]({ name: YOU }),
                hears: words["bid.hears"]({ name: "player 1" }),
                waits: null,
            },
        },
        {
            name: "says only that he opens, after two passes",
            viewer: FOREHAND,
            auction: { awaiting: "play", turn_seat: FOREHAND, facing_seat: null },
            strip: { says: words["bid.saysYou"]({ name: YOU }), hears: null, waits: null },
        },
    ])("$name", ({ viewer, auction, strip }) => {
        expect(auctionOf(inAuction(auction, viewer)).bid.strip).toEqual(strip);
    });

    it.each([
        { name: "none before the first bid", viewer: MIDDLEHAND, auction: BID_TURN, mark: null },
        { name: "„Du“ on a value he said", viewer: MIDDLEHAND, auction: STANDING_18, mark: YOU },
        { name: "the first letter of the sayer's position", viewer: FOREHAND, auction: STANDING_18, mark: "M" },
    ] as const)("marks the standing value with who said it: $name", ({ viewer, auction, mark }) => {
        expect(auctionOf(inAuction(auction, viewer)).bid.standingMark).toBe(mark);
    });

    it("tells nothing to a viewer without a bar", () => {
        expect(auctionOf(inAuction(STANDING_18)).bid).toMatchObject({ strip: null, standingMark: null });
    });
});

describe("what the badge says while the declarer decides", () => {
    const bid = words["table.bidValue"]({ value: String(BID_WON) });

    it("tells an onlooker at the moment the auction ended who plays at which bid, then the bid with who chooses", () => {
        const choosing = declaringAs(declaringAt("choosing"), REARHAND);

        expect(declaringPlaqueOf(choosing, true)).toEqual({
            line: namedSentence((gaps) => words["table.playsValue"]({ ...gaps, value: String(BID_WON) }), "player 2"),
            bid: null,
        });
        expect(declaringPlaqueOf(choosing, false)).toEqual({
            line: namedSentence(words["table.chooses"], "player 2"),
            bid,
        });
    });

    it.each([{ stage: "picked" }, { stage: "discarding" }] as const)(
        "tells a watcher who discards at the bid at stage $stage",
        ({ stage }) => {
            const line = namedSentence(words["table.discards"], "player 2");

            expect(declaringPlaqueOf(declaringAs(declaringAt(stage)), false)).toEqual({ line, bid });
        },
    );

    it("tells the declarer the bid alone, at the moment the auction ended too", () => {
        const own = declaringAs(declaringAt("choosing"), MIDDLEHAND);

        expect(declaringPlaqueOf(own, true)).toEqual({ line: null, bid });
        expect(declaringPlaqueOf(own, false)).toEqual({ line: null, bid });
    });

    it("tells every viewer the bid and the wait while the hand waits for a sitter", () => {
        for (const viewer of [FOREHAND, MIDDLEHAND, undefined]) {
            const waiting = declaringAs(declaringAt("choosing"), viewer, { waiting_seat: REARHAND });

            expect(declaringPlaqueOf(waiting, false)).toEqual({ line: words["table.waitingForPlayers"], bid });
        }
    });

    it.each([
        { case: "the game is declared", source: declaringAs(declaringAt("declared"), FOREHAND) },
        { case: "the auction runs", source: declaringAs(null, FOREHAND) },
        { case: "a Ramsch is played", source: declaringAs(null, FOREHAND, { ramsch: true }) },
        { case: "a hand is passed in", source: { ...inAuction({}), hand: null, passed_in: { next_dealer_seat: 2 } } },
    ])("says nothing once $case", ({ source }) => {
        expect(declaringPlaqueOf(source, false)).toBeNull();
    });
});
