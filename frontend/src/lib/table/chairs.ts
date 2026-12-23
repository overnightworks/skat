import type { KitWords } from "overnightworks-design/words";
import { turnOf } from "#lib/cues.ts";
import { ANSWER_MARK_WORDS } from "#lib/giveUp.ts";
import { firstCardWait, stampOf, wordLabel } from "#lib/kontra.ts";
import { openCardsOf } from "#lib/playView.ts";
import { ramschMarks } from "#lib/ramschView.ts";
import { declaredResult, withMinus } from "#lib/result.ts";
import { resultOnStage, seriesEndProposed } from "#lib/series.ts";
import { words } from "#lib/words.ts";
import { reactionName } from "../../routes/(start)/reaction.ts";
import { drawingOrder, positionWord, type Card, type Chair, type Table } from "../../routes/(start)/tables.ts";
import { chairAuction, nameIn, typedNameIn } from "./auction.ts";
import { freeChairAt } from "./choice.ts";
import { cardsHeld, chairMarks } from "./request.ts";
import type {
    ChairAuction,
    ChairCoaster,
    ChairHand,
    ChairPlace,
    ChairRole,
    ChairScene,
    ChairWord,
    Sitter,
    Thinking,
} from "./scene.ts";
import { gamePlayed, inHandOrder } from "./trumps.ts";

// Where the chairs of the drawing order stand: the two others in playing order, then the viewer's own.
const PLACES: readonly ChairPlace[] = ["left", "right", "near"];

/**
 * The seats the table waits for, whatever the phase: the auction, the declaring, a Ramsch's pushing and the play, and
 * while the first card waits for a word, the seats that owe it. None between hands and while the hand waits for a
 * sitter.
 */
export function seatsOnTurn(table: Table): readonly number[] {
    const wait = firstCardWait(table);
    if (wait !== null) return table.chairs.map((chair) => chair.seat).filter(wait.owes);
    const seat = turnOf(table)?.seat;
    return seat === undefined || seat === null ? [] : [seat];
}

/** Whether the table waits on the viewer's own chair; a watcher without a chair is never waited on. */
export function viewerIsOnTurn(table: Table): boolean {
    const own = table.chairs.find((chair) => chair.is_mine);
    return own !== undefined && seatsOnTurn(table).includes(own.seat);
}

function statesThinking(stated: NonNullable<Chair["turn_state"]>): stated is Thinking {
    return stated.thinking_seconds_left !== null;
}

function sitterOf(chair: Chair): Sitter {
    if (chair.occupant_name === null) return { kind: "free" };
    if (chair.occupant_kind === "agent") {
        const stated = chair.turn_state;
        return {
            kind: "agent",
            name: chair.occupant_name,
            away: chair.is_away,
            keepDays: chair.keep_days,
            stopped: stated?.stopped ?? null,
            thinking: stated !== null && statesThinking(stated) ? stated : null,
        };
    }
    return { kind: "person", name: chair.occupant_name, away: chair.is_away };
}

function handOf(chair: Chair, table: Table): ChairHand | null {
    if (chair.hand === null) return null;
    return {
        position: chair.hand.position,
        dealer: table.hand?.dealer_seat === chair.seat,
        cardsLeft: chair.hand.card_count,
    };
}

/** The word that names a role: the declarer plays, the others defend. */
export function roleWord(role: ChairRole): string {
    return words[role === "declarer" ? "table.plays" : "table.defends"];
}

// The declarer's seat from the declaring, else from the result that stands; none in a Ramsch, with a hand passed in and between hands.
function roleOf(table: Table, seat: number): ChairRole | null {
    const declarerSeat = table.hand?.declaring?.declarer_seat ?? declaredResult(table)?.declarer_seat;
    if (declarerSeat === undefined) return null;
    return declarerSeat === seat ? "declarer" : "defender";
}

// What the chair says in the auction: its word, else that it is out.
function auctionFact(who: string, auction: ChairAuction, mine: boolean): string | null {
    if (auction.word !== null) {
        return mine
            ? words["table.chairSaysYou"]({ word: auction.word })
            : words["table.chairSays"]({ name: who, word: auction.word });
    }
    return auction.out ? words["table.pass"] : null;
}

// Whether the chair is ready for the next deal, when the table asks; null when it does not.
function readyFact(ready: boolean | null): string | null {
    if (ready === null) return null;
    return ANSWER_MARK_WORDS[ready ? "ready" : "unready"];
}

type ChairFacts = Pick<
    ChairScene,
    "sitter" | "who" | "hand" | "role" | "auction" | "mine" | "marks" | "onTurn" | "ready" | "pushed"
>;

// Who sits there, then what holds of the sitter alone; with `thinks` it tells that the agent's model works on a turn.
function sitterFacts(sitter: Sitter, who: string, thinks: boolean, kitWords: KitWords): readonly (string | null)[] {
    return [
        sitter.kind === "free" ? words["table.chairFree"] : who,
        sitter.kind === "agent" ? words["table.chairAgent"] : null,
        thinks ? words["table.thinks"] : null,
        sitter.kind === "agent" && sitter.keepDays !== null ? kitWords["aiMark.keeps"](sitter.keepDays) : null,
        sitter.kind !== "free" && sitter.away ? words["table.seatAway"] : null,
    ];
}

// The name leads with who sits there, then tells each further fact that holds, in the order a look draws them; a look
// says the name with `thinks` only while the mark of the agent's thinking shows.
function nameOf(chair: ChairFacts, kitWords: KitWords, thinks = false): string {
    const { sitter, who, hand, role, auction, mine, marks, onTurn, ready, pushed } = chair;
    const facts = [
        ...sitterFacts(sitter, who, thinks, kitWords),
        hand === null ? null : positionWord(hand.position),
        hand?.dealer === true || auction.gives ? words["table.dealer"] : null,
        role === null ? null : roleWord(role),
        hand === null ? null : words["table.chairCards"](hand.cardsLeft),
        auctionFact(who, auction, mine),
        pushed ? words["table.push"] : null,
        ...marks.map((mark) => ANSWER_MARK_WORDS[mark]),
        readyFact(ready),
        auction.waits ? words["table.waitsForYou"] : null,
        onTurn ? words["table.chairOnTurn"] : null,
    ];
    return facts.filter((fact) => fact !== null).join(", ");
}

// The last Kontra or Re word the seat said in the running hand, which stands at its chair until the hand ends.
function wordOf(table: Table, seat: number): ChairWord | null {
    const said = table.hand?.playing?.kontra?.said.findLast((each) => each.seat === seat);
    if (said === undefined) return null;
    return { text: wordLabel(said.word), label: stampOf(table, said).label, kind: said.word };
}

// The coaster with the sitter's running total. Its word is the coaster object's, which the page names itself until a
// look carries its objects' names.
function coasterOf({ total }: Chair): ChairCoaster | null {
    if (total === null) return null;
    const text = withMinus(total);
    return { text, name: `${words[reactionName("coaster")]} ${text}` };
}

/** What the page holds of the nudge, each asked by a chair's seat. */
export interface Nudging {
    /** Whether the page offers the bell at the chair now. */
    readonly offeredAt: (seat: number) => boolean;
    /** The line the chair grumbles while its cowbell rings; none while it does not ring. */
    readonly grumblingAt: (seat: number) => string | null;
}

const NO_NUDGING: Nudging = { offeredAt: () => false, grumblingAt: () => null };

// The name of the key that nudges the chair's sitter, while the page offers the bell there.
function bellOf({ seat, occupant_name: name }: Chair, { offeredAt }: Nudging): string | null {
    return name !== null && offeredAt(seat) ? `${name} ${words["table.nudge"]}` : null;
}

// The cards the chair holds open to every viewer, in the order a hand shows them; none while it holds none.
function openOf(table: Table, chair: Chair): readonly Card[] | null {
    const cards = openCardsOf(table, chair.seat);
    return cards.length === 0 ? null : inHandOrder(cards, gamePlayed(table));
}

function faceDownOf(chair: Chair, hand: ChairHand | null, open: readonly Card[] | null): number | null {
    return chair.is_mine || open !== null || hand === null ? null : hand.cardsLeft;
}

/** What the page saw happen a moment ago, which the chairs show for as long as it stands. */
export interface Moments {
    /** A finished trick rests or glides, so no chair stands on turn, as the next lead waits for the trick to leave the felt. */
    readonly trickMoving?: boolean;
    /** The auction ended while the page watched, so the two others stand out. */
    readonly auctionWon?: boolean;
    /** The bells the page offers and the cowbells that ring; none of either unless given. */
    readonly nudging?: Nudging;
}

/** The table's three chairs, each with its place, its facts and the accessible name composed from them. */
export function chairScenes(
    table: Table,
    kitWords: KitWords,
    { trickMoving = false, auctionWon = false, nudging = NO_NUDGING }: Moments = {},
): ChairScene[] {
    const turn = trickMoving ? [] : seatsOnTurn(table);
    const resultStands = resultOnStage(table) && !seriesEndProposed(table);
    return drawingOrder(table.chairs).map((chair, index) => {
        const sitter = sitterOf(chair);
        const who = nameIn(chair);
        const hand = handOf(chair, table);
        const onTurn = turn.includes(chair.seat);
        const auction = chairAuction(table, chair.seat, auctionWon);
        const role = roleOf(table, chair.seat);
        const marks = sitter.kind === "free" ? [] : chairMarks(table, chair.seat);
        const ready = resultStands && sitter.kind !== "free" ? chair.ready : null;
        const pushed = ramschMarks(table, chair.seat).pushed;
        const open = openOf(table, chair);
        const facts: ChairFacts = {
            sitter,
            who,
            mine: chair.is_mine,
            hand,
            onTurn,
            ready,
            role,
            auction,
            marks,
            pushed,
        };
        return {
            seat: chair.seat,
            place: PLACES[index] as ChairPlace,
            ...facts,
            whoTyped: typedNameIn(chair) !== null,
            word: wordOf(table, chair.seat),
            coaster: coasterOf(chair),
            bell: bellOf(chair, nudging),
            grumble: nudging.grumblingAt(chair.seat),
            open,
            faceDown: faceDownOf(chair, hand, open),
            held: cardsHeld(table, chair.seat),
            free: freeChairAt(table, chair.seat),
            name: nameOf(facts, kitWords),
            thinkingName: sitter.kind === "agent" && sitter.thinking !== null ? nameOf(facts, kitWords, true) : null,
        };
    });
}
