import { describe, expect, it } from "vitest";
import { declaringAt, FOREHAND, MIDDLEHAND, playing, table } from "#lib/cues.fixtures.ts";
import { words } from "#lib/words.ts";
import {
    cardName,
    type Card,
    type Declaring,
    type Hand,
    type Kontra,
    type Table,
} from "../../routes/(start)/tables.ts";
import { wordLabel } from "#lib/kontra.ts";
import { followLine, handScene } from "./hand.ts";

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
function inPlay(changes: { turn: number; led?: Card; legal?: Card[]; game?: "pik" | "null"; watcher?: true }): Table {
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

    it("offers the viewer the word she may say, with the busy flag of a step sent from this version", () => {
        const dealt = inPlay({ turn: FOREHAND });
        const kontra: Kontra = {
            said: [],
            factor: 1,
            my_word: "kontra",
            first_card_waits_on: [],
            first_card_declined: [],
            my_word_answered: false,
        };
        const withWord = { ...dealt, hand: { ...(dealt.hand as Hand), playing: playing({ kontra }) } };

        expect(handScene(withWord, null)?.kontra).toEqual({
            kind: "kontra",
            word: wordLabel("kontra"),
            decline: null,
            busy: false,
        });
        expect(handScene(withWord, null, withWord.version)?.kontra?.busy).toBe(true);
    });

    it("lets the viewer give up the word the first card waits on her for", () => {
        const dealt = inPlay({ turn: FOREHAND });
        const kontra: Kontra = {
            said: [],
            factor: 1,
            my_word: "kontra",
            first_card_waits_on: [MIDDLEHAND],
            first_card_declined: [],
            my_word_answered: false,
        };
        const waiting = { ...dealt, hand: { ...(dealt.hand as Hand), playing: playing({ kontra }) } };

        expect(handScene(waiting, null)?.kontra?.decline).toBe(words["kontra.decline"]({ word: wordLabel("kontra") }));
    });

    it("shows a watcher no hand", () => {
        expect(handScene(inPlay({ turn: FOREHAND, watcher: true }), null)).toBeNull();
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
