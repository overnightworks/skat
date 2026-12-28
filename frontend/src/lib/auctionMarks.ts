import { handWaits } from "#lib/openChair.ts";
import { namedSentence, type NamedSentence } from "#lib/table/namedSentence.ts";
import { words } from "#lib/words.ts";
import {
    declarerStage,
    type Auction,
    type Chair,
    type Declaring,
    type PassedIn,
    type Table,
} from "../routes/(start)/tables.ts";

// What a chair says in a bubble: its bid, its „Ja“ to the bid that stands, or its „Weg“.
export type Bubble = { kind: "bid" | "hold"; value: number } | { kind: "pass"; value: null };
// The declarer's mark slams in as `won` at the moment the auction ended and stays as `decl` after it.
export type DeclarerMark = "won" | "decl";
export type ChairMarks = {
    bubble: Bubble | null;
    passed: boolean;
    turn: boolean;
    waits: boolean;
    declarer: DeclarerMark | null;
};

// Every chair of a passed-in hand carries the pass mark, because everyone passed.
export const PASSED_IN_MARKS: ChairMarks = { bubble: null, passed: true, turn: false, waits: false, declarer: null };

const NO_MARKS: ChairMarks = { bubble: null, passed: false, turn: false, waits: false, declarer: null };

/** Whether the chair of `seat` has said „Weg“ in the auction. */
export function hasPassed(auction: Auction, seat: number): boolean {
    return auction.steps.some((word) => word.seat === seat && word.action === "pass");
}

// A „Weg“ stands in a bubble only while it is the table's latest word; after that its chair carries the pass mark alone.
function bubbleOf(auction: Auction, seat: number): Bubble | null {
    const word = auction.steps.findLast((spoken) => spoken.seat === seat);
    if (word?.action === "pass") return auction.steps.at(-1)?.seat === seat ? { kind: "pass", value: null } : null;
    if (word?.action !== "bid" && word?.action !== "hold") return null;
    // The server names a value with every bid and every hold.
    return { kind: word.action, value: word.value as number };
}

/** The seat that said the value that stands: the latest bid, none before the first. */
export function standingSaidBy(auction: Auction): number | null {
    return auction.steps.findLast((word) => word.action === "bid")?.seat ?? null;
}

/** Who bids against whom: the chair that names the values, and the chair that hears them. */
export type Duel = { bidder: Chair; listener: Chair };

/** The duel the auction stands in, none once only one chair is left to speak. */
export function duelOf(auction: Auction, chairs: readonly Chair[]): Duel | null {
    const turn = chairs.find((chair) => chair.seat === auction.turn_seat);
    const facing = chairs.find((chair) => chair.seat === auction.facing_seat);
    if (turn === undefined || facing === undefined) return null;
    return auction.awaiting === "bid" ? { bidder: turn, listener: facing } : { bidder: facing, listener: turn };
}

// What a chair carries while the auction runs, as one viewer sees it; nothing before a deal or once it is over. While
// the hand waits for a sitter nobody is on turn, so no chair carries the turn or the wait for the viewer.
export function chairMarks(
    auction: Auction | undefined,
    seat: number,
    viewerSeat: number | undefined,
    waiting: boolean,
): ChairMarks {
    if (auction === undefined || auction.awaiting === null) return NO_MARKS;
    return {
        bubble: bubbleOf(auction, seat),
        passed: hasPassed(auction, seat),
        turn: !waiting && auction.turn_seat === seat,
        waits: !waiting && auction.turn_seat === viewerSeat && auction.facing_seat === seat,
        declarer: null,
    };
}

// While the declarer decides, the declarer carries the mark and the turn for every viewer, the turn only while the
// hand does not wait for a sitter; at the moment the auction ended the other two carry the pass mark. Nothing once the
// game is declared.
export function decidingMarks(declaring: Declaring, seat: number, justWon: boolean, waiting: boolean): ChairMarks {
    if (declaring.stage === "declared") return NO_MARKS;
    const won = justWon && declaring.stage === "choosing";
    if (seat !== declaring.declarer_seat) return { ...NO_MARKS, passed: won };
    return { ...NO_MARKS, turn: !waiting, declarer: won ? "won" : "decl" };
}

// The wait that the others see: the picked stage reads as the discarding, because to them it is the same wait.
// While the hand waits for a sitter every viewer, the declarer too, reads the value over the wait.
export type DecidingPlaque =
    { kind: "won"; text: string } | { kind: "choosing" | "discarding" | "waiting"; bid: string; line: string };

// Who plays the game at which bid; none while the declarer's chair is open or no bid is declared.
export function namedDeclarerAndBid(table: Table): NamedSentence | null {
    const value = table.hand?.auction.declared?.value;
    const name = table.chairs.find((chair) => chair.seat === table.hand?.declaring?.declarer_seat)?.occupant_name;
    return value === undefined || !name
        ? null
        : namedSentence((gaps) => words["table.playsValue"]({ ...gaps, value: String(value) }), name);
}

export function declarerAndBid(table: Table): string | null {
    const sentence = namedDeclarerAndBid(table);
    return sentence === null ? null : `${sentence.before}${sentence.name}${sentence.after}`;
}

// What the plaque says to an opponent or a watcher; the declarer's own view keeps the value alone.
export function decidingPlaque(table: Table, justWon: boolean): DecidingPlaque | null {
    const declaring = table.hand?.declaring;
    const value = table.hand?.auction.declared?.value;
    const name = table.chairs.find((chair) => chair.seat === declaring?.declarer_seat)?.occupant_name;
    const declarerLine = declarerAndBid(table);
    if (!declaring || declaring.stage === "declared" || value === undefined) return null;
    const bid = words["table.bidValue"]({ value: String(value) });
    if (handWaits(table.hand)) return { kind: "waiting", bid, line: words["table.waitingForPlayers"] };
    if (declarerStage(table) !== null || !name || declarerLine === null) return null;
    if (declaring.stage === "choosing" && justWon) return { kind: "won", text: declarerLine };
    const kind = declaring.stage === "choosing" ? "choosing" : "discarding";
    return { kind, bid, line: words[kind === "choosing" ? "table.chooses" : "table.discards"]({ name }) };
}

// The name the plaque waits for: the player on turn while they are away.
export function awayOnTurn(auction: Auction, chairs: readonly Chair[]): string | null {
    const chair = chairs.find((one) => one.seat === auction.turn_seat && one.is_away);
    return chair?.occupant_name ?? null;
}

export type PassedInScene = { dealerSeat: number | null; dealerLine: string | null };

// The next dealer shows only once the answer names one and nobody at the table is away.
export function passedInScene(passedIn: PassedIn | null, chairs: readonly Chair[]): PassedInScene | null {
    if (passedIn === null) return null;
    const dealer = chairs.find((chair) => chair.seat === passedIn.next_dealer_seat);
    if (dealer === undefined || chairs.some((chair) => chair.is_away)) return { dealerSeat: null, dealerLine: null };
    const name = dealer.occupant_name;
    return { dealerSeat: dealer.seat, dealerLine: name === null ? null : words["table.gives"]({ name }) };
}
