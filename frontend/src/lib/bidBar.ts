import { hasPassed } from "#lib/auctionMarks.ts";
import { handWaits } from "#lib/openChair.ts";
import { GAME_TOKENS, VALID_BIDS } from "#lib/wire.ts";
import {
    isSuitGame,
    type Auction,
    type AuctionAction,
    type Awaiting,
    type Game,
    type PlanChoice,
    type PlanKind,
    type PlanMode,
    type Table,
} from "../routes/(start)/tables.ts";

const LOWEST_BID = VALID_BIDS[0];

// What a blue key says now: `says` is the number it shows, which the hold lacks, whose word is „Ja“.
export type BidStep = { action: Exclude<AuctionAction, "pass">; value?: number; says?: number };
export type BidLimit = { value: number; game: Game | null; mode: PlanMode };
// His planned jump: `dropped` once it cannot be said, because the standing bid reached it or no turn to bid lies ahead.
export type BidJump = { value: number; dropped: boolean };
export type BidChip = { game: Game; value: number; lit: boolean; gone: boolean };
// One game with the value his cards reach in it.
export type BidReach = { game: Game; value: number };
// A value of the whole scale: `game` is the suit game his cards reach at it, `gone` lies below the standing bid and
// `overHand` above everything his cards reach in a suit game, where a pick takes a hold, which the first such value says.
export type ScaleValue = {
    value: number;
    game: Game | null;
    gone: boolean;
    standing: boolean;
    overHand: boolean;
    holdHint: boolean;
    mine: boolean;
};
export type BidBar = {
    onTurn: boolean;
    // Null off his turn and at the ladder's top, where only „Weg“ is left.
    step: BidStep | null;
    chips: BidChip[];
    limit: BidLimit | null;
    passAhead: boolean;
    jump: BidJump | null;
    // Whether a turn to bid lies ahead of him, so that a value said ahead is his next bid.
    bidsAhead: boolean;
    // His ask limit while the table awaits him above it.
    asked: BidLimit | null;
    // His limit lies at or below the value that stands.
    limitReached: boolean;
    scale: ScaleValue[];
    // What his cards reach in every game, by value and then by base value, which the new look's flags read.
    reach: BidReach[];
    // What his cards reach in the four suits and then in Grand, which the new look's legend names.
    legend: BidReach[];
};

function stepOf(awaiting: Awaiting, [next]: number[]): BidStep | null {
    switch (awaiting) {
        case "bid":
            return next === undefined ? null : { action: "bid", value: next, says: next };
        case "answer":
            return { action: "hold" };
        case "play":
            return { action: "play", says: LOWEST_BID };
    }
}

type Part = { auction: Auction; awaiting: Awaiting; seat: number; passed: boolean };

// A seated viewer's part in a running auction, or null: without a running auction, while the hand waits for a sitter,
// and for a viewer without a chair.
function partIn(table: Table): Part | null {
    const auction = table.hand?.auction;
    const seat = table.chairs.find((chair) => chair.is_mine)?.seat;
    if (auction === undefined || auction.awaiting === null || seat === undefined) return null;
    if (handWaits(table.hand)) return null;
    return { auction, awaiting: auction.awaiting, seat, passed: hasPassed(auction, seat) };
}

function suitGames({ hand_values: reached }: Auction): BidReach[] {
    return reached.filter((each) => isSuitGame(each.game));
}

// What his cards reach in the four suit games, which the chips, the green zone and the hold hint go by: of two games
// worth the same, the one of the higher base value stands for the value, which comes last.
function suitReach(auction: Auction): BidReach[] {
    const suits = suitGames(auction);
    return suits.filter((each, at) => suits.findLastIndex((other) => other.value === each.value) === at);
}

function suitGameAt(auction: Auction, value: number): Game | null {
    return suitReach(auction).find((each) => each.value === value)?.game ?? null;
}

// The four suits in the order the picture draws them, then Grand, each with its value, whatever order the values run in.
function legendOf({ hand_values: reached }: Auction): BidReach[] {
    return GAME_TOKENS.flatMap((game) => (game === "null" ? [] : reached.filter((each) => each.game === game)));
}

function limitOf(auction: Auction): BidLimit | null {
    const { plan } = auction;
    if (plan?.kind !== "limit" || plan.value === null || plan.mode === null) return null;
    return { value: plan.value, game: suitGameAt(auction, plan.value), mode: plan.mode };
}

function jumpOf({ plan, standing, bids_ahead: bidsAhead }: Auction): BidJump | null {
    if (plan?.kind !== "jump" || plan.value === null) return null;
    return { value: plan.value, dropped: !bidsAhead || (standing !== null && plan.value <= standing) };
}

// The bar of a seated player who has not passed, on his turn and off it.
export function bidBar(table: Table): BidBar | null {
    const part = partIn(table);
    if (part === null || part.passed) return null;
    const { auction, awaiting, seat } = part;
    const { plan, standing, hand_values: reached } = auction;
    const suits = suitReach(auction);
    const gone = (value: number): boolean => standing !== null && value < standing;
    const limit = limitOf(auction);
    const handTop = Math.max(...suits.map((each) => each.value));
    const firstOverHand = VALID_BIDS.find((value) => value > handTop);
    const onTurn = auction.turn_seat === seat;
    return {
        onTurn,
        step: onTurn ? stepOf(awaiting, auction.values) : null,
        chips: suits.map(({ game, value }) => ({ game, value, lit: limit?.value === value, gone: gone(value) })),
        limit,
        passAhead: plan?.kind === "pass",
        jump: jumpOf(auction),
        bidsAhead: auction.bids_ahead,
        asked: onTurn && awaiting !== "play" ? limit : null,
        limitReached: limit !== null && standing !== null && limit.value <= standing,
        scale: VALID_BIDS.map((value) => ({
            value,
            game: suitGameAt(auction, value),
            gone: gone(value),
            standing: value === standing,
            overHand: value > handTop,
            holdHint: value === firstOverHand,
            mine: limit?.value === value,
        })),
        reach: reached,
        legend: legendOf(auction),
    };
}

// Every game his cards reach at a value of the scale, which the new look flags there.
export function flagsAt(bar: BidBar, value: number): Game[] {
    return bar.reach.filter((each) => each.value === value).map((each) => each.game);
}

// His fixed limit once the table said „Weg“ for him above it, which stays in his sight while the auction runs.
export function passedLimit(table: Table): BidLimit | null {
    const part = partIn(table);
    if (!part?.passed) return null;
    const limit = limitOf(part.auction);
    return limit?.mode === "fixed" ? limit : null;
}

// A limit at `value` keeps the mode he chose before; his first limit asks.
export function limitAt(bar: BidBar, value: number): PlanChoice {
    return { kind: "limit", value, mode: bar.limit?.mode ?? "ask" };
}

// A tap on a chip sets its value as his limit, and a tap on the lit chip takes the limit back.
export function chipTap(bar: BidBar, value: number): PlanChoice {
    return bar.limit?.value === value ? null : limitAt(bar, value);
}

// The limit's other mode: a limit that asks above itself passes there, and one that passes asks.
export function limitFlipped({ value, mode }: BidLimit): PlanChoice {
    return { kind: "limit", value, mode: mode === "ask" ? "fixed" : "ask" };
}

// „Weg“ off his turn says it ahead, and a second tap takes it back.
export function passAheadTap(bar: BidBar): PlanChoice {
    return bar.passAhead ? null : { kind: "pass" };
}

// The plan a tap takes back, which its line says for a moment; a tap that sets a plan takes none back.
export function takenBack(table: Table, choice: PlanChoice): PlanKind | null {
    return choice === null ? (table.hand?.auction.plan?.kind ?? null) : null;
}

// The value he picked on the scale, until the auction has passed it.
export function livePick(bar: BidBar, picked: number | null): number | null {
    return bar.scale.some((each) => each.value === picked && !each.gone) ? picked : null;
}

// What the blue key says with a value picked on the scale: a bidder says the picked value at once, which is the jump;
// a responder's answer and forehand's 18 stay as they are.
export function stepWith(bar: BidBar, pick: number | null): BidStep | null {
    const { step } = bar;
    if (pick === null || step?.action !== "bid" || step.value === undefined || pick < step.value) return step;
    return { action: "bid", value: pick, says: pick };
}

// What the blue key says off his turn with a value picked above the standing bid: that value said ahead as his next bid,
// which jumps over the values between when it is not the next one. None on his turn, where `stepWith` says it, and none
// while no turn to bid lies ahead of him.
export function jumpWith(bar: BidBar, pick: number | null): { value: number; jumps: boolean } | null {
    if (bar.onTurn || !bar.bidsAhead) return null;
    const open = bar.scale.filter((each) => !each.gone && !each.standing);
    return pick !== null && open.some((each) => each.value === pick)
        ? { value: pick, jumps: pick !== open[0]?.value }
        : null;
}

// A tap on the jump key says that value ahead, and a tap on the key of the jump that stands takes it back.
export function jumpTap(bar: BidBar, value: number): PlanChoice {
    return bar.jump?.value === value ? null : { kind: "jump", value };
}

// What the „bis“ key says and does: the value he picked, else his limit; none while he has neither. A tap on it sets the
// limit at that value, or takes it back when it already is the limit (`chipTap`).
export function limitKey(bar: BidBar, pick: number | null): { value: number; limit: boolean } | null {
    const value = pick ?? bar.limit?.value ?? null;
    return value === null ? null : { value, limit: bar.limit?.value === value };
}
