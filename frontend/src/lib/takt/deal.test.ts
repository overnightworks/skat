import { describe, expect, it } from "vitest";
import { MOTION_SETS } from "#lib/motionSets.ts";
import {
    dealSeconds,
    dealtTimeline,
    MOST_MOVING_AT_ONCE,
    type Dealt,
    type DealtCard,
    type DealtFlight,
} from "#lib/takt/deal.ts";
import type { Place, Pose } from "#lib/takt/timeline.ts";
import type { Position } from "../../routes/(start)/tables.ts";

const SEED = "table/1/8";
const SETS = Object.values(MOTION_SETS);
const ARCHING = MOTION_SETS.verspielt;
const RESTING: Pose = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 };

const DECK: Place = { x: 320, y: 250, width: 38, turn: 14 };
const IN_A_FAN: Place = { x: 60, y: 120, width: 21, turn: 0 };
const IN_THE_HAND: Place = { x: 195, y: 790, width: 74, turn: 0 };
const ON_THE_FELT: Place = { x: 195, y: 370, width: 46, turn: 0 };

// The viewer sits at seat 0 and gives, so the seat after it is Vorhand.
const VIEWER = 0;
const SEATS: readonly { seat: number; position: Position }[] = [
    { seat: 1, position: "forehand" },
    { seat: 2, position: "middlehand" },
    { seat: VIEWER, position: "rearhand" },
];
const TEN = Array.from({ length: 10 }, (_, index) => index);

const inTheHandOf = (seat: number, index: number): Dealt => ({
    to: "hand",
    seat,
    position: (SEATS.find((each) => each.seat === seat) as (typeof SEATS)[number]).position,
    index,
});
const SKAT: readonly Dealt[] = [0, 1].map((index) => ({ to: "skat", index }));
const EVERY_CARD: readonly Dealt[] = [
    ...SEATS.flatMap(({ seat }) => TEN.map((index) => inTheHandOf(seat, index))),
    ...SKAT,
];

// A card as the viewer's page lays it: his own turn up in his hand, every other shows its back where it rests.
function seen(dealt: Dealt): DealtCard {
    if (dealt.to === "skat") return { dealt, from: DECK, to: ON_THE_FELT, sides: "back" };
    return dealt.seat === VIEWER
        ? { dealt, from: DECK, to: IN_THE_HAND, sides: "turns-up" }
        : { dealt, from: DECK, to: IN_A_FAN, sides: "back" };
}

// A number as its first six decimal places say it, where a sum of seconds leaves a last place open.
const sixPlaces = (value: number): number => Math.round(value * 1e6) / 1e6 + 0;

const whose = (dealt: Dealt): string => (dealt.to === "skat" ? "skat" : dealt.position);

// Where a pose draws a card on the page that rests at `rests`, for a place that stands straight.
const drawnAt = (rests: Place, pose: Pose): { x: number; y: number; turn: number; width: number } => ({
    x: rests.x + pose.x,
    y: rests.y + pose.y,
    turn: rests.turn + pose.turn,
    width: rests.width * pose.tall,
});

describe.each(SETS)("a deal in $id", (set) => {
    const flightOf = (dealt: Dealt, seed = SEED): DealtFlight => dealtTimeline(set, seed, seen(dealt));

    it("goes in packets of three, the skat's two, four and three, clockwise from Vorhand", () => {
        const packets = Map.groupBy(EVERY_CARD, (dealt) => flightOf(dealt).leavesAfter);
        const inOrder = [...packets].sort(([first], [second]) => first - second).map(([, cards]) => cards);

        expect(inOrder.map((cards) => [whose(cards[0] as Dealt), cards.length])).toEqual([
            ["forehand", 3],
            ["middlehand", 3],
            ["rearhand", 3],
            ["skat", 2],
            ["forehand", 4],
            ["middlehand", 4],
            ["rearhand", 4],
            ["forehand", 3],
            ["middlehand", 3],
            ["rearhand", 3],
        ]);
        expect(inOrder.map((cards) => new Set(cards.map(whose)).size)).toEqual(inOrder.map(() => 1));
    });

    it("deals a hand its cards along its fan, a packet after the one before it", () => {
        const leaves = TEN.map((index) => flightOf(inTheHandOf(VIEWER, index)).leavesAfter);

        expect(leaves).toEqual([...leaves].sort((sooner, later) => sooner - later));
    });

    it.each(EVERY_CARD)(
        "lets the card of $to $index lie on the deck until it leaves and rest in its place",
        (dealt) => {
            const card = seen(dealt);
            const { leavesAfter, seconds, tracks } = flightOf(dealt);
            const waiting = drawnAt(card.to, tracks.card(0));

            expect(waiting).toEqual(drawnAt(card.to, tracks.card(leavesAfter)));
            expect(waiting.x).toBeCloseTo(DECK.x, 6);
            expect(waiting.y).toBeCloseTo(DECK.y, 6);
            expect(waiting.turn).toBeCloseTo(DECK.turn, 6);
            expect(waiting.width).toBeCloseTo(DECK.width, 6);
            expect(Object.values(tracks.card(seconds)).map(sixPlaces)).toEqual(Object.values(RESTING));
        },
    );

    it("is over when the last card rests, and no card rests later than the set's deal lasts", () => {
        const rests = EVERY_CARD.map((dealt) => flightOf(dealt).seconds);

        expect(Math.max(...rests)).toBe(dealSeconds(set));
    });

    it("lasts the same wherever the cards rest", () => {
        const elsewhere = (dealt: Dealt): DealtCard => ({ ...seen(dealt), from: ON_THE_FELT, to: DECK });

        expect(EVERY_CARD.map((dealt) => dealtTimeline(set, SEED, elsewhere(dealt)).seconds)).toEqual(
            EVERY_CARD.map((dealt) => flightOf(dealt).seconds),
        );
    });

    it("turns the viewer's own cards up and shows the back of every other all the way", () => {
        const own = flightOf(inTheHandOf(VIEWER, 0));
        const other = flightOf(inTheHandOf(1, 0));

        expect(own.tracks.rear?.(own.seconds)).toBe(0);
        expect(other.tracks.rear).toBeUndefined();
    });

    it("holds no more parts at once than a deal may, the ones that wait on the deck included", () => {
        const held = EVERY_CARD.flatMap((dealt) => Object.keys(flightOf(dealt).tracks));

        expect(held.length).toBeLessThanOrEqual(MOST_MOVING_AT_ONCE);
    });

    it("is the same deal for the same game", () => {
        const poses = (seed: string): Pose[] =>
            EVERY_CARD.map((dealt) => {
                const { leavesAfter, tracks } = flightOf(dealt, seed);
                return tracks.card(leavesAfter + set.hand.carrySeconds / 2);
            });

        expect(poses(SEED)).toEqual(poses(SEED));
    });

    it("flies a card the same way for the seat that holds it and for one that sees its back", () => {
        const dealt = inTheHandOf(VIEWER, 4);
        const { leavesAfter, tracks: held } = flightOf(dealt);
        const { tracks: hidden } = dealtTimeline(set, SEED, { ...seen(dealt), sides: "back" });
        const way = ({ x, y, turn }: Pose): number[] => [x, y, turn];
        const midway = leavesAfter + set.hand.carrySeconds / 2;

        expect(way(hidden.card(midway))).toEqual(way(held.card(midway)));
    });
});

describe("a deal in a set that carries a card in a bow", () => {
    // Every card laid between the same two places, so only what the deal draws for it tells two flights apart.
    const midway = (dealt: Dealt, seed: string): Pose => {
        const { leavesAfter, tracks } = dealtTimeline(ARCHING, seed, {
            ...seen(dealt),
            to: ON_THE_FELT,
            sides: "back",
        });
        return tracks.card(leavesAfter + ARCHING.hand.carrySeconds / 2);
    };

    it("flies no two cards alike", () => {
        const flights = EVERY_CARD.map((dealt) => JSON.stringify(midway(dealt, SEED)));

        expect(new Set(flights).size).toBe(EVERY_CARD.length);
    });

    it("flies another deal in another game", () => {
        const first = EVERY_CARD[0] as Dealt;

        expect(midway(first, "table/1/9")).not.toEqual(midway(first, SEED));
    });
});

describe("the set „dezent“", () => {
    it("deals in less time than „verspielt“", () => {
        expect(dealSeconds(MOTION_SETS.dezent)).toBeLessThan(dealSeconds(MOTION_SETS.verspielt));
    });
});
