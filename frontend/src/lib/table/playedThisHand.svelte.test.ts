import { afterEach, describe, expect, it } from "vitest";
import { table } from "#lib/cues.fixtures.ts";
import type { Cue } from "#lib/cues.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { playedThisHand, resetPlayedThisHand, tellPlayedThisHand } from "./playedThisHand.svelte.ts";

const TABLE = table(1, [10, 10, 10]);
const ACE: Card = { suit: "kreuz", rank: "ace" };
const KING: Card = { suit: "herz", rank: "king" };
const NUDGE: Cue = { kind: "nudged", seat: 1, pick: 0 };
const DEALT: Cue = { kind: "dealt" };
const played = (card: Card): Cue => ({ kind: "card-played", seat: 1, card });

afterEach(resetPlayedThisHand);

describe("the cards this page saw played", () => {
    it("are every card an update brought since the hand was dealt, in the order they were played", () => {
        tellPlayedThisHand(TABLE, [played(ACE)]);
        tellPlayedThisHand(TABLE, [NUDGE, played(KING)]);

        expect(playedThisHand()).toEqual([ACE, KING]);
    });

    it("are none for the first table, whose cards lie as it stands", () => {
        tellPlayedThisHand(TABLE, [played(ACE)]);

        tellPlayedThisHand(undefined, []);

        expect(playedThisHand()).toEqual([]);
    });

    it("are forgotten on a deal, which the card played after it survives", () => {
        tellPlayedThisHand(TABLE, [played(ACE)]);

        tellPlayedThisHand(TABLE, [DEALT, played(KING)]);

        expect(playedThisHand()).toEqual([KING]);
    });

    it("are none after a reset", () => {
        tellPlayedThisHand(TABLE, [played(ACE)]);

        resetPlayedThisHand();

        expect(playedThisHand()).toEqual([]);
    });
});
