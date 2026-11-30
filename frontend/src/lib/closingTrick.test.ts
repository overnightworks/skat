import { describe, expect, it } from "vitest";
import { closeHand, closeTricks, cuesOfClosedTricks } from "#lib/closingTrick.ts";
import { closedHandOrdinal, cuesBetween } from "#lib/cues.ts";
import { declaringAt, FOREHAND, MIDDLEHAND, REARHAND, table } from "#lib/cues.fixtures.ts";
import {
    afterTheLastCard,
    beforeTheDecidingCard,
    beforeTheLastCard,
    HERZ_NINE,
    KREUZ_ACE,
    KREUZ_KING,
    sheetOfTheLastTrick,
    sheetOfTrickThree,
} from "#lib/closingTrick.fixtures.ts";
import { LOST_GAME, ramschResult, table as tableWithResult } from "#lib/result.fixtures.ts";
import type { GameSheet, Hand, Playing, Table } from "../routes/(start)/tables.ts";

describe("the hand that the last card ends", () => {
    it.each([
        { name: "a declared game", next: afterTheLastCard },
        { name: "a Ramsch", next: { ...afterTheLastCard, result: ramschResult([0, 0, 0], [0, 0, 0], {}) } },
    ])("is the ordinal of the result of $name that a page which watched its play receives", ({ next }) => {
        expect(closedHandOrdinal(beforeTheLastCard, next)).toBe(next.result?.ordinal);
    });

    it.each([
        {
            name: "a give-up, which has no last trick",
            next: { ...afterTheLastCard, ...tableWithResult(FOREHAND, { ...LOST_GAME, ending: "given-up" }) },
        },
        { name: "a table whose hand still runs", next: { ...beforeTheLastCard, version: 9 } },
        { name: "a table with no result", next: { ...afterTheLastCard, result: null } },
    ])("is none for $name", ({ next }) => {
        expect(closedHandOrdinal(beforeTheLastCard, next)).toBeNull();
    });

    it("is none for a page that watched no play", () => {
        expect(closedHandOrdinal({ ...afterTheLastCard, version: 8 }, afterTheLastCard)).toBeNull();
    });
});

const IN_THE_NINTH_TRICK = [
    { seat: FOREHAND, card: KREUZ_KING },
    { seat: MIDDLEHAND, card: HERZ_NINE },
    { seat: REARHAND, card: KREUZ_ACE },
];

describe("the last trick of a hand that the game sheet names", () => {
    it("shows the felt as the trick that finished, taken by the sheet's taker, and every pile counted", () => {
        const held = closeHand(beforeTheLastCard, afterTheLastCard, sheetOfTheLastTrick(MIDDLEHAND));

        expect(held?.version).toBe(afterTheLastCard.version);
        expect(held?.chairs.map((chair) => chair.hand?.card_count)).toEqual([0, 0, 0]);
        expect(held?.hand?.own_cards).toEqual([]);
        expect(held?.hand?.playing).toMatchObject({
            current_trick: [],
            last_trick: { cards: [KREUZ_KING, HERZ_NINE, KREUZ_ACE], leader_seat: FOREHAND, taker_seat: MIDDLEHAND },
            taken: [
                { seat: 1, tricks: 3 },
                { seat: 2, tricks: 4 },
                { seat: 3, tricks: 3 },
            ],
        });
    });

    it("keeps a chair that has no hand without one", () => {
        const withEmptyChair: Table = {
            ...beforeTheLastCard,
            chairs: beforeTheLastCard.chairs.map((chair, index) => (index === 0 ? { ...chair, hand: null } : chair)),
        };

        const held = closeHand(withEmptyChair, afterTheLastCard, sheetOfTheLastTrick(MIDDLEHAND));

        expect(held?.chairs.map((chair) => chair.hand?.card_count)).toEqual([undefined, 0, 0]);
    });

    it("tells the cards laid and then the trick taken, so the card lands before the trick rests", () => {
        const held = closeHand(beforeTheLastCard, afterTheLastCard, sheetOfTheLastTrick(MIDDLEHAND));

        expect(held && cuesBetween(beforeTheLastCard, held)).toEqual([
            { kind: "card-played", seat: REARHAND, card: KREUZ_ACE },
            {
                kind: "trick-taken",
                trick: { cards: [KREUZ_KING, HERZ_NINE, KREUZ_ACE], leader_seat: FOREHAND, taker_seat: MIDDLEHAND },
            },
        ]);
    });

    it("lays every card of the trick the page did not see when it missed an update", () => {
        const behind = table(7, [1, 1, 1], { current: [] });
        const held = closeHand(behind, afterTheLastCard, sheetOfTheLastTrick(MIDDLEHAND));

        const cues = held === null ? [] : cuesBetween(behind, held);
        expect(cues.filter((cue) => cue.kind === "card-played")).toHaveLength(3);
        expect(cues.at(-1)?.kind).toBe("trick-taken");
    });

    it("tells the cards and the trick taken of every trick that forced cards played in one update", () => {
        const lastTrick = [
            { seat: FOREHAND, card: HERZ_NINE },
            { seat: MIDDLEHAND, card: KREUZ_ACE },
            { seat: REARHAND, card: KREUZ_KING },
        ];
        const sheet = sheetOfTheLastTrick(FOREHAND);
        const tricks = sheet.cards?.tricks ?? [];
        const ninth = { ...tricks[8], cards: IN_THE_NINTH_TRICK, taker_seat: MIDDLEHAND };
        const behind = {
            sheet: {
                ...sheet,
                cards: { ...sheet.cards, tricks: [...tricks.slice(0, 8), ninth, { ...tricks[9], cards: lastTrick }] },
            },
        };

        const behindByATrick = table(8, [1, 1, 2], { current: IN_THE_NINTH_TRICK.slice(0, 2) });
        const closed = closeTricks(behindByATrick, afterTheLastCard, behind.sheet as GameSheet);
        const cues = cuesOfClosedTricks(behindByATrick, closed);

        expect(closed.map((each) => each.hand?.playing?.last_trick?.cards)).toEqual([
            IN_THE_NINTH_TRICK.map(({ card }) => card),
            lastTrick.map(({ card }) => card),
        ]);
        expect(closed.at(-1)?.chairs.map((chair) => chair.hand?.card_count)).toEqual([0, 0, 0]);
        expect(cues.filter((cue) => cue.kind === "card-played")).toHaveLength(4);
        expect(cues.filter((cue) => cue.kind === "trick-taken")).toHaveLength(2);
    });

    it("takes from each hand only the card it laid when the game is decided before its last trick", () => {
        const held = closeHand(beforeTheDecidingCard, afterTheLastCard, sheetOfTrickThree);

        expect(held?.chairs.map((chair) => chair.hand?.card_count)).toEqual([7, 7, 7]);
        expect(held?.hand?.own_cards).toHaveLength(7);
        expect(held?.hand?.own_cards).not.toContainEqual(KREUZ_ACE);
        expect(held && cuesBetween(beforeTheDecidingCard, held)).toEqual([
            { kind: "card-played", seat: REARHAND, card: KREUZ_ACE },
            {
                kind: "trick-taken",
                trick: { cards: [KREUZ_KING, HERZ_NINE, KREUZ_ACE], leader_seat: FOREHAND, taker_seat: REARHAND },
            },
        ]);
    });

    it("leaves a Ramsch without a declarer", () => {
        const ramsch: Table = { ...beforeTheLastCard, hand: { ...(beforeTheLastCard.hand as Hand), declaring: null } };

        const held = closeHand(ramsch, afterTheLastCard, sheetOfTheLastTrick(MIDDLEHAND));

        expect(held?.hand?.declaring).toBeNull();
    });

    it("takes the laid card from the open cards of a declarer who plays open and from a hand laid open", () => {
        const shownCards = (beforeTheDecidingCard.hand as Hand).own_cards;
        const open = {
            ...beforeTheDecidingCard,
            hand: {
                ...(beforeTheDecidingCard.hand as Hand),
                declaring: { ...declaringAt("picked"), declarer_seat: REARHAND, open_cards: shownCards },
                playing: {
                    ...((beforeTheDecidingCard.hand as Hand).playing as Playing),
                    open_hands: [{ seat: REARHAND, cards: shownCards }],
                },
            },
        };

        const held = closeHand(open, afterTheLastCard, sheetOfTrickThree);

        const kept = shownCards.filter((card) => card !== KREUZ_ACE);
        expect(held?.hand?.declaring?.open_cards).toEqual(kept);
        expect(held?.hand?.playing?.open_hands).toEqual([{ seat: REARHAND, cards: kept }]);
    });

    it.each([
        { name: "a sheet that kept no cards", sheet: { ...sheetOfTheLastTrick(1), cards: null } },
        { name: "a last trick with no taker", sheet: sheetOfTheLastTrick(null) },
        { name: "a sheet that cannot be read", sheet: null },
    ])("is none for $name", ({ sheet }) => {
        expect(closeHand(beforeTheLastCard, afterTheLastCard, sheet)).toBeNull();
    });
});
