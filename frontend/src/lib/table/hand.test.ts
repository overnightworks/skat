import { describe, expect, it } from "vitest";
import { declaringAt, FOREHAND, kontraWith, MIDDLEHAND, playing, table } from "#lib/cues.fixtures.ts";
import { words } from "#lib/words.ts";
import {
    cardName,
    type Card,
    type Declaring,
    type Hand,
    type Pushing,
    type Kontra,
    type Table,
} from "../../routes/(start)/tables.ts";
import { wordLabel } from "#lib/kontra.ts";
import { followLine, handScene } from "./hand.ts";
import { FOREHAND as PUSHER, table as pushTable } from "#lib/pushView.fixtures.ts";

const JACK: Card = { suit: "karo", rank: "jack" };
const HERZ_ACE: Card = { suit: "herz", rank: "ace" };
const PIK_TEN: Card = { suit: "pik", rank: "ten" };
const KARO_KING: Card = { suit: "karo", rank: "king" };
const OWN: Card[] = [PIK_TEN, HERZ_ACE, KARO_KING, JACK];

function declaredAs(game: "pik" | "null"): Declaring {
    return {
        ...declaringAt("declared"),
        declaration: { game, hand: false, ouvert: false, announcement: "none" },
    };
}

// A hand in play: the viewer sits at `MIDDLEHAND` holding `OWN`, and `turn` is the seat on turn.
function inPlay(changes: {
    turn: number;
    led?: Card;
    legal?: Card[];
    game?: "pik" | "null";
    watcher?: true;
    kontra?: Kontra;
}): Table {
    const dealt = table(1, [4, 4, 4], { declaring: declaredAs(changes.game ?? "pik"), current: [] });
    const hand = dealt.hand as Hand;
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({
            ...chair,
            is_mine: changes.watcher !== true && chair.seat === MIDDLEHAND,
        })),
        hand: {
            ...hand,
            own_cards: changes.watcher === true ? [] : OWN,
            playing: playing({
                turn_seat: changes.turn,
                current_trick: changes.led === undefined ? [] : [{ seat: FOREHAND, card: changes.led }],
                legal_cards: changes.legal ?? [],
                kontra: changes.kontra ?? null,
            }),
        },
    };
}

describe("handScene", () => {
    it("shows the own cards in the game's order, each with its name and its trump mark", () => {
        const scene = handScene(inPlay({ turn: FOREHAND }), null);

        expect(scene?.cards.map(({ card }) => card)).toEqual([JACK, PIK_TEN, HERZ_ACE, KARO_KING]);
        expect(scene?.cards.map(({ trump }) => trump)).toEqual([true, true, false, false]);
        expect(scene?.cards.map(({ name }) => name)).toEqual([JACK, PIK_TEN, HERZ_ACE, KARO_KING].map(cardName));
        expect(scene?.name).toBe(words["play.handName"]);
    });

    it("marks only the legal cards playable on the viewer's turn", () => {
        const scene = handScene(inPlay({ turn: MIDDLEHAND, legal: [HERZ_ACE, PIK_TEN] }), null);

        expect(scene?.cards.filter(({ playable }) => playable).map(({ card }) => card)).toEqual([PIK_TEN, HERZ_ACE]);
    });

    it("marks no card playable off turn", () => {
        const scene = handScene(inPlay({ turn: FOREHAND, legal: [HERZ_ACE] }), null);

        expect(scene?.cards.some(({ playable }) => playable)).toBe(false);
    });

    it("marks the lifted card", () => {
        const scene = handScene(inPlay({ turn: MIDDLEHAND, legal: OWN }), HERZ_ACE);

        expect(scene?.cards.filter(({ lifted }) => lifted).map(({ card }) => card)).toEqual([HERZ_ACE]);
    });

    it.each([
        ["off turn in a hand in play", { turn: FOREHAND }, true],
        ["on turn", { turn: MIDDLEHAND, legal: OWN }, false],
    ] as const)("turns the cards to keys that choose ahead %s: %s", (_name, changes, marking) => {
        expect(handScene(inPlay(changes), null)?.marking).toBe(marking);
    });

    it("offers no key that chooses ahead before the play starts", () => {
        expect(handScene(decidingAt("choosing"), null)?.marking).toBe(false);
    });

    it("marks the card chosen ahead and says its line only while the cards are keys", () => {
        const off = handScene(inPlay({ turn: FOREHAND }), null, null, undefined, HERZ_ACE);
        const on = handScene(inPlay({ turn: MIDDLEHAND, legal: OWN }), null, null, undefined, HERZ_ACE);

        expect(off?.cards.filter(({ ahead }) => ahead).map(({ card }) => card)).toEqual([HERZ_ACE]);
        expect(off?.aheadLine).toBe(words["play.aheadLine"]);
        expect(on?.aheadLine).toBeNull();
        expect(handScene(inPlay({ turn: FOREHAND }), null)?.aheadLine).toBeNull();
    });

    it("offers the viewer the word she may say, with the busy flag of a step sent from this version", () => {
        const withWord = inPlay({ turn: FOREHAND, kontra: kontraWith({ my_word: "kontra" }) });

        expect(handScene(withWord, null)?.kontra).toEqual({
            kind: "kontra",
            word: wordLabel("kontra"),
            decline: null,
            busy: false,
        });
        expect(handScene(withWord, null, withWord.version)?.kontra?.busy).toBe(true);
    });

    it("lets the viewer give up the word the first card waits on her for", () => {
        const waiting = inPlay({
            turn: FOREHAND,
            kontra: kontraWith({ my_word: "kontra", first_card_waits_on: [MIDDLEHAND] }),
        });

        expect(handScene(waiting, null)?.kontra?.decline).toBe(words["kontra.decline"]({ word: wordLabel("kontra") }));
    });

    it("shows a watcher no hand", () => {
        expect(handScene(inPlay({ turn: FOREHAND, watcher: true }), null)).toBeNull();
    });
});

// The viewer is the declarer, who decides at `stage` with `OWN` in her hand.
function decidingAt(stage: Declaring["stage"]): Table {
    const dealt = table(1, [4, 4, 4], { declaring: declaringAt(stage) });
    const hand = dealt.hand as Hand;
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === MIDDLEHAND })),
        hand: { ...hand, own_cards: OWN },
    };
}

describe("handScene while the declarer decides", () => {
    it("sorts and edges the hand to the game she tapped", () => {
        const tapped = handScene(decidingAt("picked"), null, null, { game: "herz", picked: [] });

        expect(tapped?.cards.map(({ card }) => card)).toEqual([JACK, HERZ_ACE, PIK_TEN, KARO_KING]);
        expect(tapped?.cards.map(({ trump }) => trump)).toEqual([true, true, false, false]);
    });

    it("sorts each jack among its suit once Null is tapped, with no trump edge", () => {
        const tapped = handScene(decidingAt("picked"), null, null, { game: "null", picked: [] });

        const order = tapped?.cards.map(({ card }) => card) ?? [];
        expect(Math.abs(order.indexOf(JACK) - order.indexOf(KARO_KING))).toBe(1);
        expect(tapped?.cards.some(({ trump }) => trump)).toBe(false);
    });

    it("follows no game before one is tapped, as before the declaring", () => {
        expect(handScene(decidingAt("picked"), null)?.cards.map(({ card }) => card)).toEqual(
            handScene(decidingAt("choosing"), null)?.cards.map(({ card }) => card),
        );
    });

    it("marks the cards she picked for the skat, and holds them off while a step is under way", () => {
        const picking = decidingAt("discarding");

        const scene = handScene(picking, null, null, { game: null, picked: [HERZ_ACE] });
        expect(scene?.picking).toEqual({ disabled: false });
        expect(scene?.cards.filter(({ picked }) => picked === true).map(({ card }) => card)).toEqual([HERZ_ACE]);
        expect(handScene(picking, null, picking.version)?.picking).toEqual({ disabled: true });
    });

    it("marks the cards the server names as taken from the skat, and says so in each one's name", () => {
        const picking = decidingAt("discarding");
        const taken: Table = { ...picking, hand: { ...(picking.hand as Hand), from_skat: [KARO_KING, JACK] } };

        const marked = handScene(taken, null)?.cards.filter(({ fromSkat }) => fromSkat);

        expect(marked?.map(({ card }) => card)).toEqual([JACK, KARO_KING]);
        expect(marked?.map(({ name }) => name)).toEqual(
            [JACK, KARO_KING].map((card) => words["play.fromSkat"]({ card: cardName(card) })),
        );
    });

    it("marks no card as taken from the skat while the server names none", () => {
        const scene = handScene(decidingAt("discarding"), null);

        expect(scene?.cards.some(({ fromSkat }) => fromSkat)).toBe(false);
        expect(scene?.cards.map(({ name }) => name)).toEqual(scene?.cards.map(({ card }) => cardName(card)));
    });

    it.each(["choosing", "picked"] as const)("marks no card picked and offers no picking at the stage %s", (stage) => {
        const scene = handScene(decidingAt(stage), null, null, { game: null, picked: [HERZ_ACE] });

        expect(scene?.picking).toBeNull();
        expect(scene?.cards.every(({ picked }) => picked === null)).toBe(true);
    });
});

// A Ramsch's seat on turn put the skat in its hand and picks two cards, of which the rules keep the jacks.
function ramschPutsBack(mine: number): Table {
    const dealt = pushTable(mine, "discarding", { own_cards: OWN });
    const hand = dealt.hand as Hand;
    return { ...dealt, hand: { ...hand, pushing: { ...(hand.pushing as Pushing), put_back_cards: [HERZ_ACE] } } };
}

describe("handScene while a Ramsch's seat puts the skat back", () => {
    it("offers picking, and lets only the cards the rules name go back", () => {
        const scene = handScene(ramschPutsBack(PUSHER), null, null, { game: null, picked: [HERZ_ACE] });

        expect(scene?.picking).toEqual({ disabled: false });
        expect(scene?.cards.filter(({ mayPick }) => mayPick).map(({ card }) => card)).toEqual([HERZ_ACE]);
        expect(scene?.cards.filter(({ picked }) => picked === true).map(({ card }) => card)).toEqual([HERZ_ACE]);
    });

    it("lets every card go back while the declarer picks", () => {
        const scene = handScene(decidingAt("discarding"), null);

        expect(scene?.cards.every(({ mayPick }) => mayPick)).toBe(true);
    });

    it("offers no picking to a seat that is not on turn", () => {
        const dealt = ramschPutsBack(PUSHER);
        const watching = { ...dealt, chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: false })) };

        expect(handScene(watching, null)?.picking).toBeNull();
    });
});

describe("followLine", () => {
    it.each([
        ["a card of a suit", HERZ_ACE, words["play.followSuit"]({ suit: "Herz" })],
        ["a trump", JACK, words["play.followTrump"]],
    ])("tells the player on turn what a led %s asks", (_name, led, line) => {
        expect(followLine(inPlay({ turn: MIDDLEHAND, led, legal: OWN }))).toBe(line);
    });

    it("counts a jack as its own suit in a Null game", () => {
        expect(followLine(inPlay({ turn: MIDDLEHAND, led: JACK, legal: OWN, game: "null" }))).toBe(
            words["play.followSuit"]({ suit: "Karo" }),
        );
    });

    it.each([
        ["no card is led", inPlay({ turn: MIDDLEHAND, legal: OWN })],
        ["it is not the viewer's turn", inPlay({ turn: FOREHAND, led: HERZ_ACE })],
    ])("says nothing when %s", (_name, table) => {
        expect(followLine(table)).toBeNull();
    });
});
