import { describe, expect, it } from "vitest";
import { declaringAt, table } from "#lib/cues.fixtures.ts";
import { RAMSCH_PLAYS_AS } from "#lib/wire.ts";
import type { Card, Game, Hand, Table } from "../../routes/(start)/tables.ts";
import { gamePlayed, inHandOrder, isTrump, playingSuit } from "./trumps.ts";

const KREUZ_JACK: Card = { suit: "kreuz", rank: "jack" };
const KARO_JACK: Card = { suit: "karo", rank: "jack" };
const HERZ_ACE: Card = { suit: "herz", rank: "ace" };
const HERZ_SEVEN: Card = { suit: "herz", rank: "seven" };
const PIK_TEN: Card = { suit: "pik", rank: "ten" };

function declaredAs(game: Game): Table {
    const declaring = {
        ...declaringAt("declared"),
        declaration: { game, hand: false, ouvert: false, announcement: "none" },
    };
    return table(1, [10, 10, 10], { declaring: declaring as Hand["declaring"] });
}

describe("isTrump", () => {
    it.each([
        { game: "herz", card: HERZ_SEVEN, trump: true },
        { game: "herz", card: PIK_TEN, trump: false },
        { game: "herz", card: KARO_JACK, trump: true },
        { game: "grand", card: HERZ_ACE, trump: false },
        { game: "grand", card: KREUZ_JACK, trump: true },
        { game: "null", card: KREUZ_JACK, trump: false },
        { game: null, card: KREUZ_JACK, trump: false },
    ] as const)("tells $card in the game $game as trump: $trump", ({ game, card, trump }) => {
        expect(isTrump(card, game)).toBe(trump);
    });
});

describe("playingSuit", () => {
    it("counts a jack as trump and any other card as its own suit", () => {
        expect(playingSuit(KARO_JACK, "pik")).toBe("trump");
        expect(playingSuit(HERZ_ACE, "pik")).toBe("herz");
    });

    it("counts the jack as its own suit in a Null game", () => {
        expect(playingSuit(KARO_JACK, "null")).toBe("karo");
    });
});

describe("gamePlayed", () => {
    it("is the declared game", () => {
        expect(gamePlayed(declaredAs("karo"))).toBe("karo");
    });

    it("is the game a Ramsch plays as", () => {
        const dealt = table(1, [10, 10, 10], { declaring: null });

        expect(gamePlayed({ ...dealt, hand: { ...(dealt.hand as Hand), ramsch: true } })).toBe(RAMSCH_PLAYS_AS);
    });

    it("is none before a game is declared", () => {
        expect(gamePlayed(table(1, [10, 10, 10], { declaring: null }))).toBeNull();
    });
});

describe("inHandOrder", () => {
    it("shows the trumps first, highest first, and then each other suit by its ranks", () => {
        const hand = [PIK_TEN, HERZ_SEVEN, HERZ_ACE, KARO_JACK, KREUZ_JACK];

        expect(inHandOrder(hand, "herz")).toEqual([KREUZ_JACK, KARO_JACK, HERZ_ACE, HERZ_SEVEN, PIK_TEN]);
    });

    it("lays the hand out as Grand does before a game is known", () => {
        expect(inHandOrder([HERZ_ACE, KARO_JACK], null)).toEqual([KARO_JACK, HERZ_ACE]);
    });
});
