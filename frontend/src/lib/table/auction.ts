import {
    awayOnTurn,
    chairMarks,
    decidingMarks,
    decidingPlaque,
    duelOf,
    hasPassed,
    passedInScene,
    standingSaidBy,
    type Bubble,
} from "#lib/auctionMarks.ts";
import type { NamedSentence } from "#lib/table/namedSentence.ts";
import { bidBar, passedLimit, type BidBar, type BidLimit } from "#lib/bidBar.ts";
import { handWaits } from "#lib/openChair.ts";
import { resultOnStage } from "#lib/series.ts";
import { tableRules, type TableRules } from "#lib/tableRules.ts";
import { words } from "#lib/words.ts";
import {
    bidLineWhileDeclaring,
    positionWord,
    type Auction,
    type Chair,
    type ChairHand,
    type Hand,
    type Table,
} from "../../routes/(start)/tables.ts";

/** What a chair says of the auction: its last word, whether it is out, whether it waits for the viewer, whether it gives next. */
export interface ChairAuction {
    /** „18“, „Ja“, or „Weg“ while it is the table's latest word. */
    readonly word: string | null;
    readonly out: boolean;
    /** The chair waits for the viewer's word. */
    readonly waits: boolean;
    /** The chair gives next after a hand passed in. */
    readonly gives: boolean;
}

/** The value that stands and who said it: „von Ben“, or „von dir“ for the viewer. */
export interface Standing {
    readonly value: number;
    readonly by: string;
}

/** What stands in place of the running auction: the verdict of a hand passed in or aborted, or what the table waits for. */
export interface AuctionPlaque {
    readonly kind: "passed-in" | "aborted" | "waiting";
    readonly text: string;
    /** Who gives next after a hand passed in, or what a wait for a sitter waits for. */
    readonly line: string | null;
    /** The table's rules, only while it waits for people with no hand dealt and their options are known. */
    readonly rules: TableRules | null;
}

/** Who says, who hears and who waits, by name with „Du“ for the viewer: the bidder's clause leads and holds the value said. */
export interface BidStrip {
    readonly says: string;
    /** None once the forehand opens after two passes. */
    readonly hears: string | null;
    /** None once only two chairs are left. */
    readonly waits: string | null;
}

/** The viewer's part in the auction: his bar, his limit once passed, the version the table stands at, and what his panel tells of the others. */
export interface BidPart {
    readonly bar: BidBar | null;
    readonly passed: BidLimit | null;
    readonly version: number;
    readonly strip: BidStrip | null;
    /** Who said the value that stands: „Du“, or the first letter of the sayer's position as the chair's plate writes it. */
    readonly standingMark: string | null;
}

/** The auction of the table as every viewer sees it. */
export interface AuctionScene {
    /** The auction runs: its value and its duel stand on the felt. */
    readonly running: boolean;
    /** None before the first bid. */
    readonly standing: Standing | null;
    /** Who bids and who hears, as a sentence. */
    readonly duel: string | null;
    readonly plaque: AuctionPlaque | null;
    readonly bid: BidPart;
}

/** What the badge says while the declarer decides: the line that tells who decides, and the bid it is played at. */
export interface DeclaringPlaque {
    /**
     * A sentence about the declarer comes parted at the name: who chooses or discards, and at the moment the auction
     * ended who plays at which bid, said alone. None for the declarer's own page, which reads the bid alone.
     */
    readonly line: string | NamedSentence | null;
    readonly bid: string | null;
}

const QUIET: ChairAuction = { word: null, out: false, waits: false, gives: false };

function wordOf(bubble: Bubble | null): string | null {
    if (bubble === null) return null;
    if (bubble.kind === "bid") return String(bubble.value);
    return words[bubble.kind === "hold" ? "bid.hold" : "bid.pass"];
}

type Voice = "says" | "hears" | "waits";

// The clause of a chair: its name and the verb, which the viewer's own chair says in the second person.
function clauseOf(voice: Voice, chair: Chair): string {
    const key = chair.is_mine ? (`bid.${voice}You` as const) : (`bid.${voice}` as const);
    return words[key]({ name: nameIn(chair) });
}

function stripOf(auction: Auction, chairs: readonly Chair[]): BidStrip {
    const duel = duelOf(auction, chairs);
    if (duel === null) {
        const turn = chairs.find((chair) => chair.seat === auction.turn_seat) as Chair;
        return { says: clauseOf("says", turn), hears: null, waits: null };
    }
    const { bidder, listener } = duel;
    const waiting = chairs.find((chair) => chair !== bidder && chair !== listener && !hasPassed(auction, chair.seat));
    const value = auction.awaiting === "answer" ? ` ${String(auction.standing)}` : "";
    return {
        says: `${clauseOf("says", bidder)}${value}`,
        hears: clauseOf("hears", listener),
        waits: waiting === undefined ? null : clauseOf("waits", waiting),
    };
}

function standingSayer(auction: Auction, chairs: readonly Chair[]): Chair {
    return chairs.find((chair) => chair.seat === standingSaidBy(auction)) as Chair;
}

function standingMarkOf(auction: Auction, chairs: readonly Chair[]): string | null {
    if (auction.standing === null) return null;
    const said = standingSayer(auction, chairs);
    return said.is_mine ? words["table.sideYou"] : positionWord((said.hand as ChairHand).position).slice(0, 1);
}

/** The viewer's part in the auction of `table`. */
export function bidPartOf(table: Table): BidPart {
    const bar = bidBar(table);
    // A bar means a seated viewer in a running auction.
    const auction = bar === null ? null : (table.hand as Hand).auction;
    return {
        bar,
        passed: passedLimit(table),
        version: table.version,
        strip: auction === null ? null : stripOf(auction, table.chairs),
        standingMark: auction === null ? null : standingMarkOf(auction, table.chairs),
    };
}

/**
 * What the chair at `seat` says of the auction: nothing once the auction is over, but that the two others are out at the
 * moment it ended (`auctionWon`), and every chair is out when the hand passed in.
 */
export function chairAuction(table: Table, seat: number, auctionWon = false): ChairAuction {
    const passedIn = passedInScene(table.passed_in, table.chairs);
    if (passedIn !== null) return { word: null, out: true, waits: false, gives: passedIn.dealerSeat === seat };
    const { hand } = table;
    if (hand?.declaring)
        return { ...QUIET, out: decidingMarks(hand.declaring, seat, auctionWon, handWaits(hand)).passed };
    const viewer = table.chairs.find((chair) => chair.is_mine)?.seat;
    const marks = chairMarks(hand?.auction, seat, viewer, handWaits(hand));
    return { word: wordOf(marks.bubble), out: marks.passed, waits: marks.waits, gives: false };
}

/** The name somebody typed that `nameIn` answers with for the chair; null where it answers with skat's own word. */
export function typedNameIn(chair: Chair): string | null {
    return chair.is_mine ? null : chair.occupant_name;
}

/** How the table names the chair: „Du“ for the viewer's own, else who sits there, or that the seat is free. */
export function nameIn(chair: Chair): string {
    return typedNameIn(chair) ?? words[chair.is_mine ? "table.sideYou" : "table.seatFree"];
}

function standingOf(table: Table): Standing | null {
    const auction = table.hand?.auction;
    if (auction?.standing == null) return null;
    const said = standingSayer(auction, table.chairs);
    const by = said.is_mine ? words["table.standingByYou"] : words["table.standingBy"]({ name: nameIn(said) });
    return { value: auction.standing, by };
}

function plaqueOf(table: Table, away: string | null): AuctionPlaque | null {
    const passedIn = passedInScene(table.passed_in, table.chairs);
    if (passedIn !== null)
        return { kind: "passed-in", text: words["table.passedIn"], line: passedIn.dealerLine, rules: null };
    if (table.hand === null) {
        if (table.aborted !== null) return { kind: "aborted", text: words["table.aborted"], line: null, rules: null };
        const rules = table.options === null ? null : tableRules(table.options, table.bock);
        return { kind: "waiting", text: words["table.waitingForPlayers"], line: null, rules };
    }
    if (handWaits(table.hand)) {
        return { kind: "waiting", text: words["table.bidding"], line: words["table.waitingForPlayers"], rules: null };
    }
    if (away !== null) {
        return { kind: "waiting", text: words["table.waitingFor"]({ names: away }), line: null, rules: null };
    }
    return null;
}

/**
 * The auction of `table`: what runs, what stands in its place, and the viewer's bid control. While the page deals the
 * hand (`dealing`), the viewer's part carries no bar, so his keys come with the last card; every word of the auction
 * stands at once all the same.
 */
export function auctionOf(table: Table, dealing = false): AuctionScene {
    const { hand } = table;
    const part = bidPartOf(table);
    const bid = dealing ? { ...part, bar: null } : part;
    const over = resultOnStage(table) || (table.aborted !== null && hand !== null) || Boolean(hand?.declaring);
    if (over || (hand !== null && hand.auction.awaiting === null)) {
        return { running: false, standing: null, duel: null, plaque: null, bid };
    }
    const away = hand === null ? null : awayOnTurn(hand.auction, table.chairs);
    const plaque = plaqueOf(table, away);
    const duel = hand === null ? null : duelOf(hand.auction, table.chairs);
    const running = plaque === null;
    return {
        running,
        standing: running ? standingOf(table) : null,
        duel:
            running && duel !== null
                ? words["table.duel"]({ bidder: nameIn(duel.bidder), listener: nameIn(duel.listener) })
                : null,
        plaque,
        bid,
    };
}

/** What the badge says while the declarer decides, as today's plaque does; none once the game is declared, in a Ramsch and between hands. */
export function declaringPlaqueOf(table: Table, auctionWon: boolean): DeclaringPlaque | null {
    const deciding = decidingPlaque(table, auctionWon);
    if (deciding === null) {
        const bid = bidLineWhileDeclaring(table);
        return bid === null ? null : { line: null, bid };
    }
    if (deciding.kind === "won") return { line: deciding.declared, bid: null };
    return { line: deciding.line, bid: deciding.bid };
}
