import { describe, expect, it } from "vitest";
import { MOTION_SETS } from "#lib/motionSets.ts";
import {
    dealSeconds,
    dealtTimeline,
    landingSlots,
    MOST_MOVING_AT_ONCE,
    stepsEndAfter,
    turnsInAWave,
    waveTimeline,
    type Dealt,
    type DealtCard,
    type DealtFlight,
    type DealtWave,
    type OwnDealtCard,
} from "#lib/takt/deal.ts";
import { turnOverSeconds } from "#lib/takt/handling.ts";
import { drawnAt } from "#lib/takt/timeline.fixtures.ts";
import type { Place, Pose } from "#lib/takt/timeline.ts";
import type { Card, Position } from "../../routes/(start)/tables.ts";

const SEED = "table/1/8";
const SETS = Object.values(MOTION_SETS);
const WITH_A_WAVE = SETS.filter(turnsInAWave);
const WITHOUT_A_WAVE = SETS.filter((set) => !turnsInAWave(set));
type DealingSet = (typeof SETS)[number];
const ARCHING = MOTION_SETS.verspielt;
const RESTING: Pose = { x: 0, y: 0, turn: 0, wide: 1, tall: 1, opacity: 1 };

const DECK: Place = { x: 320, y: 250, width: 38, turn: 14 };
const IN_A_FAN: Place = { x: 60, y: 120, width: 21, turn: 0 };
const ON_THE_FELT: Place = { x: 195, y: 370, width: 46, turn: 0 };

// The viewer sits at seat 0 and gives, so the seat after it is Vorhand.
const VIEWER = 0;
const SEATS: readonly { seat: number; position: Position }[] = [
    { seat: 1, position: "forehand" },
    { seat: 2, position: "middlehand" },
    { seat: VIEWER, position: "rearhand" },
];
const TEN = Array.from({ length: 10 }, (_, index) => index);
// The viewer's own fan: each card's place, a little further along and turned a little more than the one before it.
const IN_THE_HAND: readonly Place[] = TEN.map((index) => ({
    x: 40 + 35 * index,
    y: 790,
    width: 74,
    turn: 2 * index - 9,
}));
const OWN_CARD: Card = { suit: "karo", rank: "seven" };

type DealtToAHand = Extract<Dealt, { to: "hand" }>;
const inTheHandOf = (seat: number, index: number): DealtToAHand => ({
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

// One of the viewer's own cards as his page lays it in a set: dealt as the place of the fan it lands in, which is its
// own unless the set mixes them, and resting at its own.
function ownSeen(set: DealingSet, dealt: DealtToAHand, seed = SEED): OwnDealtCard {
    const own = landingSlots(set, seed, VIEWER, TEN.length).indexOf(dealt.index);
    return {
        dealt,
        card: OWN_CARD,
        from: DECK,
        to: IN_THE_HAND[dealt.index] as Place,
        rests: IN_THE_HAND[own] as Place,
        sides: "turns-up",
    };
}

// A card as the viewer's page lays it in a set: his own end face up in his hand, every other shows its back where it
// rests.
function seen(set: DealingSet, dealt: Dealt, seed = SEED): DealtCard {
    if (dealt.to === "skat") return { dealt, from: DECK, to: ON_THE_FELT, sides: "back" };
    return dealt.seat === VIEWER ? ownSeen(set, dealt, seed) : { dealt, from: DECK, to: IN_A_FAN, sides: "back" };
}

// Where on the page a card's pose draws it, in the frame its element rests in.
const onThePage = (card: DealtCard, pose: Pose): Place => drawnAt(card.rests ?? card.to, pose);

function expectAt(drawn: Place, place: Place): void {
    expect(drawn.x).toBeCloseTo(place.x, 6);
    expect(drawn.y).toBeCloseTo(place.y, 6);
    expect(drawn.turn).toBeCloseTo(place.turn, 6);
    expect(drawn.width).toBeCloseTo(place.width, 6);
}

// A number as its first six decimal places say it, where a sum of seconds leaves a last place open.
const sixPlaces = (value: number): number => Math.round(value * 1e6) / 1e6 + 0;

const whose = (dealt: Dealt): string => (dealt.to === "skat" ? "skat" : dealt.position);

describe.each(SETS)("a deal in $id", (set) => {
    const flightOf = (dealt: Dealt, seed = SEED): DealtFlight => dealtTimeline(set, seed, seen(set, dealt, seed));
    const OWN = TEN.map((index) => inTheHandOf(VIEWER, index));
    // What the viewer's own cards play after their flights: a wave and a sort in a set that deals with them, else nothing.
    const waves = (): DealtWave[] =>
        turnsInAWave(set) ? OWN.map((dealt) => waveTimeline(set, SEED, ownSeen(set, dealt))) : [];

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
        "lets the card of $to $index lie on the deck until it leaves and land in its place",
        (dealt) => {
            const card = seen(set, dealt);
            const { leavesAfter, seconds, tracks } = flightOf(dealt);
            const waiting = onThePage(card, tracks.card(0));

            expect(waiting).toEqual(onThePage(card, tracks.card(leavesAfter)));
            expectAt(waiting, DECK);
            expectAt(onThePage(card, tracks.card(seconds)), card.to);
        },
    );

    it("is over when the last card rests, and no card rests later than the set's deal lasts", () => {
        const flights = EVERY_CARD.map((dealt) => flightOf(dealt).seconds);
        const rests = Math.max(...flights, ...waves().map(({ seconds }) => seconds));

        expect(rests).toBeLessThanOrEqual(dealSeconds(set));
        // A card that slides to its place waits its own short time first, which the set's stagger bounds.
        expect(dealSeconds(set) - rests).toBeLessThan(set.hand.staggerSeconds);
    });

    it("ends each step as the next one's first packet leaves the deck, and the last as the last card has landed", () => {
        const flights = EVERY_CARD.map((dealt) => flightOf(dealt));
        const leaves = [...new Set(flights.map(({ leavesAfter }) => leavesAfter))].sort((one, other) => one - other);
        // Three packets of three, the skat's one, three of four and three of three.
        const firstOfEachStep = [leaves[0], leaves[3], leaves[4], leaves[7]];

        expect([0, ...stepsEndAfter(set)]).toEqual([
            ...firstOfEachStep,
            Math.max(...flights.map(({ seconds }) => seconds)),
        ]);
    });

    it("lasts the same wherever the cards rest", () => {
        const elsewhere = (dealt: Dealt): DealtCard => ({ ...seen(set, dealt), from: ON_THE_FELT, to: DECK });

        expect(EVERY_CARD.map((dealt) => dealtTimeline(set, SEED, elsewhere(dealt)).seconds)).toEqual(
            EVERY_CARD.map((dealt) => flightOf(dealt).seconds),
        );
    });

    it("turns the viewer's own cards up and shows the back of every other all the way", () => {
        // What an own card plays last shows how it ends: its flight, or the wave where the set deals with one.
        const own = waves()[0] ?? flightOf(inTheHandOf(VIEWER, 0));
        const other = flightOf(inTheHandOf(1, 0));

        expect(own.tracks.rear?.(own.seconds)).toBe(0);
        expect(other.tracks.rear).toBeUndefined();
    });

    it("holds no more parts at once than a deal may, the ones that wait on the deck included", () => {
        // A part is one side of one card: what a card plays after its flight plays on the parts its flight moved.
        const partsOf = (dealt: Dealt, tracks: object): string[] =>
            Object.keys(tracks).map((part) => `${JSON.stringify(dealt)}/${part}`);
        const flown = EVERY_CARD.flatMap((dealt) => partsOf(dealt, flightOf(dealt).tracks));
        const turned = waves().flatMap(({ tracks }, index) => partsOf(OWN[index] as Dealt, tracks));

        expect(new Set([...flown, ...turned]).size).toBeLessThanOrEqual(MOST_MOVING_AT_ONCE);
        expect(new Set(flown)).toEqual(new Set([...flown, ...turned]));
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
        const holder = seen(set, dealt);
        // The seat that sees its back draws a back that rests where the card lands.
        const onlooker: DealtCard = { dealt, from: holder.from, to: holder.to, sides: "back" };
        const { leavesAfter, tracks: held } = flightOf(dealt);
        const { tracks: hidden } = dealtTimeline(set, SEED, onlooker);
        const way = ({ x, y, turn }: Place): number[] => [x, y, turn].map(sixPlaces);
        const midway = leavesAfter + set.hand.carrySeconds / 2;

        expect(way(onThePage(onlooker, hidden.card(midway)))).toEqual(way(onThePage(holder, held.card(midway))));
    });

    it("lands the viewer's own cards in every place of the fan once, the same for the same game", () => {
        const slots = landingSlots(set, SEED, VIEWER, TEN.length);

        expect([...slots].sort((one, other) => one - other)).toEqual(TEN);
        expect(landingSlots(set, SEED, VIEWER, TEN.length)).toEqual(slots);
    });
});

describe.each(WITH_A_WAVE)("a deal with a wave in $id", (set) => {
    const OWN = TEN.map((index) => ownSeen(set, inTheHandOf(VIEWER, index)));
    const flightOf = (card: DealtCard): DealtFlight => dealtTimeline(set, SEED, card);
    const waveOf = (card: OwnDealtCard): DealtWave => waveTimeline(set, SEED, card);
    const lastLands = Math.max(...EVERY_CARD.map((dealt) => flightOf(seen(set, dealt)).seconds));

    it("lands the viewer's own cards in mixed places, another order in another game", () => {
        expect(landingSlots(set, SEED, VIEWER, TEN.length)).not.toEqual(TEN);
        expect(landingSlots(set, "table/1/9", VIEWER, TEN.length)).not.toEqual(
            landingSlots(set, SEED, VIEWER, TEN.length),
        );
    });

    it.each(OWN)("lands the own card of place $dealt.index face down where it is dealt to", (card) => {
        const { seconds, tracks } = flightOf(card);

        expectAt(onThePage(card, tracks.card(seconds)), card.to);
        expect(tracks.rear?.(seconds)).toBe(1);
    });

    it.each(OWN)("turns the own card of place $dealt.index over only after the last card has landed", (card) => {
        const flight = flightOf(card);
        const { turnsAfter, tracks } = waveOf(card);

        expect(turnsAfter).toBeGreaterThanOrEqual(lastLands);
        expect(tracks.rear(turnsAfter)).toBe(1);
        expect(Object.values(tracks.card(turnsAfter)).map(sixPlaces)).toEqual(
            Object.values(flight.tracks.card(flight.seconds)).map(sixPlaces),
        );
    });

    it("turns the own cards over one after another along the fan", () => {
        const turns = OWN.map((card) => waveOf(card).turnsAfter);

        expect(new Set(turns).size).toBe(OWN.length);
        expect(turns).toEqual([...turns].sort((sooner, later) => sooner - later));
    });

    it("slides no own card along the fan before the last of them has turned over", () => {
        const lastTurned = Math.max(...OWN.map((card) => waveOf(card).turnsAfter)) + turnOverSeconds(set.hand);
        // A card that turns is lifted where it lies, so it stays over its place across the page.
        const across = OWN.map((card) => sixPlaces(onThePage(card, waveOf(card).tracks.card(lastTurned)).x));

        expect(across).toEqual(OWN.map((card) => card.to.x));
    });

    it.each(OWN)("ends the own card of place $dealt.index at its own place, face up", (card) => {
        const { seconds, tracks } = waveOf(card);

        expect(Object.values(tracks.card(seconds)).map(sixPlaces)).toEqual(Object.values(RESTING));
        expect(tracks.rear(seconds)).toBe(0);
    });
});

describe.each(WITHOUT_A_WAVE)("a deal without a wave in $id", (set) => {
    it("flies every own card straight to its own place, and is over as the last card lands", () => {
        const own = TEN.map((index) => ownSeen(set, inTheHandOf(VIEWER, index)));
        const rests = own.map((card) => {
            const { seconds, tracks } = dealtTimeline(set, SEED, card);
            return Object.values(tracks.card(seconds)).map(sixPlaces);
        });
        const lands = EVERY_CARD.map((dealt) => dealtTimeline(set, SEED, seen(set, dealt)).seconds);

        expect(landingSlots(set, SEED, VIEWER, TEN.length)).toEqual(TEN);
        for (const rest of rests) expect(rest).toEqual(Object.values(RESTING));
        expect(Math.max(...lands)).toBe(dealSeconds(set));
    });
});

describe("a deal in a set that carries a card in a bow", () => {
    // Every card laid between the same two places, so only what the deal draws for it tells two flights apart.
    const midway = (dealt: Dealt, seed: string): Pose => {
        const { leavesAfter, tracks } = dealtTimeline(ARCHING, seed, {
            dealt,
            from: DECK,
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
