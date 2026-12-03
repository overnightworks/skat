import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FOREHAND, MIDDLEHAND, playing, table } from "#lib/cues.fixtures.ts";
import { TABLE_CARD_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import { words } from "#lib/words.ts";
import type { Card, Hand, Table } from "../../routes/(start)/tables.ts";
import { chairTalk, resetChairTalk } from "./chairTalk.svelte.ts";
import { surfaceIntents } from "./intents.ts";
import {
    cardIsUnderWay,
    fallAhead,
    markAhead,
    playTalk,
    resetPlayTalk,
    sendCard,
    settleLift,
    tapCard,
} from "./playTalk.svelte.ts";

const ID = "a".repeat(32);
const ACE: Card = { suit: "herz", rank: "ace" };
const TEN: Card = { suit: "pik", rank: "ten" };

// The viewer is on turn at the middlehand and may play both cards, or is not on turn.
function atTable(onTurn: boolean): Table {
    const dealt = table(7, [2, 2, 2]);
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === MIDDLEHAND })),
        hand: {
            ...(dealt.hand as Hand),
            own_cards: [ACE, TEN],
            playing: playing({ turn_seat: onTurn ? MIDDLEHAND : FOREHAND, legal_cards: [ACE, TEN] }),
        },
    };
}

function answerWith(response: Response): void {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
}

function sentCards(): { path: string; suit: string; rank: string }[] {
    return vi.mocked(fetch).mock.calls.map(([path, init]) => ({
        path: path as string,
        ...(JSON.parse((init as { body: string }).body) as { suit: string; rank: string }),
    }));
}

describe("the play of the own hand", () => {
    const told: string[] = [];
    const tell = (note: string): void => {
        told.push(note);
    };

    beforeEach(() => {
        told.length = 0;
        answerWith(Response.json(atTable(false)));
    });

    afterEach(() => {
        resetPlayTalk();
        vi.unstubAllGlobals();
    });

    it("lifts a card on the first tap and moves the lift to another card", () => {
        tapCard(ID, atTable(true), ACE, tell);
        expect(playTalk.lifted).toEqual(ACE);

        tapCard(ID, atTable(true), TEN, tell);
        expect(playTalk.lifted).toEqual(TEN);
        expect(sentCards()).toEqual([]);
    });

    it("plays the lifted card on the second tap and holds it under way until the table moves on", () => {
        const open = atTable(true);
        tapCard(ID, open, ACE, tell);

        tapCard(ID, open, ACE, tell);

        expect(sentCards()).toMatchObject([{ path: `${TABLES_PATH}/${ID}${TABLE_CARD_SUFFIX}`, ...ACE }]);
        expect(cardIsUnderWay(open)).toBe(true);
        expect(cardIsUnderWay({ ...open, version: open.version + 1 })).toBe(false);
    });

    it("tells a refused play and frees the card", async () => {
        answerWith(new Response(null, { status: 409 }));
        const open = atTable(true);

        expect(await sendCard(ID, open, ACE, tell)).toBe(false);

        expect(told).toEqual(["", words["play.commandFailed"]]);
        expect(cardIsUnderWay(open)).toBe(false);
    });

    it("drops the lift once it is not the viewer's turn", () => {
        tapCard(ID, atTable(true), ACE, tell);

        settleLift(atTable(true));
        expect(playTalk.lifted).toEqual(ACE);

        settleLift(atTable(false));
        expect(playTalk.lifted).toBeNull();
    });

    it("tells a refused play on the table's note when it goes through the intents", async () => {
        answerWith(new Response(null, { status: 409 }));
        const intents = surfaceIntents(atTable(true));

        intents.lift(ACE);
        intents.lift(ACE);
        await vi.waitFor(() => {
            expect(chairTalk.note).toBe(words["play.commandFailed"]);
        });

        expect(await intents.play(TEN)).toBe(false);
        resetChairTalk();
    });
});

describe("a card chosen ahead", () => {
    const told: string[] = [];
    const tell = (note: string): void => {
        told.push(note);
    };

    // The viewer holds the ace and the ten; the table lets only `legal` go and a card of herz was led.
    function onTurnWith(legal: Card[]): Table {
        const open = atTable(true);
        const hand = open.hand as Hand;
        const led = { seat: FOREHAND, card: { suit: "herz", rank: "king" } as Card };
        return {
            ...open,
            hand: { ...hand, playing: playing({ turn_seat: MIDDLEHAND, legal_cards: legal, current_trick: [led] }) },
        };
    }

    beforeEach(() => {
        told.length = 0;
        answerWith(Response.json(atTable(false)));
    });

    afterEach(() => {
        resetPlayTalk();
        vi.unstubAllGlobals();
    });

    it("is chosen by a tap, moved by a tap on another card and taken back by a second tap, and sends nothing", () => {
        markAhead(ACE);
        expect(playTalk.ahead).toEqual(ACE);

        markAhead(TEN);
        expect(playTalk.ahead).toEqual(TEN);

        markAhead(TEN);
        expect(playTalk.ahead).toBeNull();
        expect(sentCards()).toEqual([]);
    });

    it("falls on the viewer's turn with one command and is cleared as it is sent", () => {
        markAhead(ACE);

        fallAhead(ID, atTable(true), false, tell);
        fallAhead(ID, atTable(true), false, tell);

        expect(sentCards()).toMatchObject([{ path: `${TABLES_PATH}/${ID}${TABLE_CARD_SUFFIX}`, ...ACE }]);
        expect(playTalk.ahead).toBeNull();
    });

    it("stays chosen while it is not the viewer's turn", () => {
        markAhead(ACE);

        fallAhead(ID, atTable(false), false, tell);

        expect(playTalk.ahead).toEqual(ACE);
        expect(sentCards()).toEqual([]);
    });

    it("stays chosen while a trick moves on the stage", () => {
        markAhead(ACE);

        fallAhead(ID, atTable(true), true, tell);

        expect(playTalk.ahead).toEqual(ACE);
        expect(sentCards()).toEqual([]);
    });

    it("stays chosen while a card of this page is under way", () => {
        const open = atTable(true);
        playTalk.sentAtVersion = open.version;
        markAhead(ACE);

        fallAhead(ID, open, false, tell);

        expect(playTalk.ahead).toEqual(ACE);
        expect(sentCards()).toEqual([]);
    });

    it("stays chosen while a request holds the hand", () => {
        const open = atTable(true);
        const hand = open.hand as Hand;
        const held = {
            ...open,
            hand: {
                ...hand,
                playing: playing({ turn_seat: MIDDLEHAND, legal_cards: [ACE, TEN], open_play_seat: FOREHAND }),
            },
        };
        markAhead(ACE);

        fallAhead(ID, held, false, tell);

        expect(playTalk.ahead).toEqual(ACE);
        expect(sentCards()).toEqual([]);
    });

    it("is dropped on the turn when the table does not offer it, and the note says what to follow", () => {
        markAhead(TEN);

        fallAhead(ID, onTurnWith([ACE]), false, tell);

        expect(playTalk.ahead).toBeNull();
        expect(sentCards()).toEqual([]);
        expect(told).toEqual([words["play.aheadNotAllowed"]({ reason: words["play.followSuit"]({ suit: "Herz" }) })]);
    });

    it("is dropped once no hand of the viewer is in play or the card is no longer held", () => {
        markAhead(ACE);
        settleLift(atTable(false));
        expect(playTalk.ahead).toEqual(ACE);

        settleLift({ ...atTable(false), hand: { ...(atTable(false).hand as Hand), own_cards: [TEN] } });
        expect(playTalk.ahead).toBeNull();

        markAhead(ACE);
        settleLift({ ...atTable(false), hand: { ...(atTable(false).hand as Hand), playing: null } });
        expect(playTalk.ahead).toBeNull();
    });

    it("is dropped once the table shows the viewer no hand", () => {
        markAhead(ACE);
        settleLift({ ...atTable(false), hand: null });
        expect(playTalk.ahead).toBeNull();
    });

    it("is forgotten by a reset", () => {
        markAhead(ACE);

        resetPlayTalk();

        expect(playTalk.ahead).toBeNull();
    });

    it("goes through the intents", () => {
        surfaceIntents(atTable(false)).ahead(ACE);

        expect(playTalk.ahead).toEqual(ACE);
    });
});
