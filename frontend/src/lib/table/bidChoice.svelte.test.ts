// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { bidBar, type BidBar, type ScaleValue } from "#lib/bidBar.ts";
import { EVERY_HAND_DEALT, FOREHAND, MIDDLEHAND, table as dealtTable } from "#lib/cues.fixtures.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Hand, Table } from "../../routes/(start)/tables.ts";
import type { BidPart } from "./auction.ts";
import { BidChoice, bidSentence, HOLD_MILLISECONDS, TAKEN_BACK_MILLISECONDS } from "./bidChoice.svelte.ts";
import type { AuctionIntents, PlanSet } from "./intents.ts";

const REACHED = [{ game: "herz", value: 30 }] as const;
const ABOVE_HAND: ScaleValue = {
    value: 40,
    game: null,
    gone: false,
    standing: false,
    overHand: true,
    holdHint: true,
    mine: false,
};
const WITHIN_HAND: ScaleValue = { ...ABOVE_HAND, value: 24, overHand: false, holdHint: false };

// The bar of the middlehand, answering the forehand's bid.
function seatedBar(): BidBar {
    const dealt: Table = dealtTable(1, EVERY_HAND_DEALT, { declaring: null });
    const seated: Table = {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === MIDDLEHAND })),
        hand: {
            ...(dealt.hand as Hand),
            auction: auctionWith({
                turn_seat: MIDDLEHAND,
                facing_seat: FOREHAND,
                awaiting: "answer",
                standing: 18,
                hand_values: [...REACHED],
            }),
        },
    };
    return bidBar(seated) as BidBar;
}

describe("the bid control's choice", () => {
    const watched = $state<{ part: BidPart }>({
        part: { bar: null, passed: null, version: 1, strip: null, standingMark: null },
    });
    let sending: { step: boolean; plan: PlanSet | null };
    let stopped: () => void;
    let choice: BidChoice;

    beforeEach(() => {
        vi.useFakeTimers();
        watched.part = { bar: seatedBar(), passed: null, version: 1, strip: null, standingMark: null };
        sending = { step: true, plan: { takenBack: null, version: 1 } };
        const send: AuctionIntents = {
            step: () => Promise.resolve(sending.step),
            plan: () => Promise.resolve(sending.plan),
        };
        stopped = $effect.root(() => {
            choice = new BidChoice(
                () => watched.part,
                () => send,
            );
        });
        flushSync();
    });

    afterEach(() => {
        stopped();
        vi.useRealTimers();
    });

    it("picks a value above his cards only after a hold, and a slip of the finger picks nothing", () => {
        choice.press(ABOVE_HAND);
        expect(choice.held).toBe(40);
        vi.advanceTimersByTime(HOLD_MILLISECONDS - 1);
        choice.release();
        vi.advanceTimersByTime(HOLD_MILLISECONDS);
        expect(choice.picked).toBeNull();
        expect(choice.held).toBeNull();

        choice.press(ABOVE_HAND);
        vi.advanceTimersByTime(HOLD_MILLISECONDS);
        expect(choice.picked).toBe(40);
        expect(choice.held).toBeNull();
    });

    it("holds nothing on a value his cards reach", () => {
        choice.press(WITHIN_HAND);

        expect(choice.held).toBeNull();
    });

    it.each([
        { name: "a pointer's click above his cards", value: ABOVE_HAND, presses: 1, picked: null },
        { name: "a keyboard's press above his cards", value: ABOVE_HAND, presses: 0, picked: 40 },
        { name: "a pointer's click within his cards", value: WITHIN_HAND, presses: 1, picked: 24 },
    ])("is $name", ({ value, presses, picked }) => {
        choice.tap(value, presses);

        expect(choice.picked).toBe(picked);
    });

    it("opens and closes the scale and drops a pick with it", () => {
        choice.toggleScale();
        choice.tap(WITHIN_HAND, 1);
        expect(choice.open).toBe(true);

        choice.toggleScale();

        expect(choice.open).toBe(false);
        expect(choice.picked).toBeNull();
    });

    it("keeps his keys off from a step until the table brings its next version", async () => {
        await choice.say("hold");
        expect(choice.disabled).toBe(true);

        watched.part = { ...watched.part, version: 2 };

        expect(choice.disabled).toBe(false);
    });

    it("frees his keys at once when the table refuses the step", async () => {
        sending.step = false;

        await choice.say("hold");

        expect(choice.disabled).toBe(false);
    });

    it("keeps his keys off after a plan that stepped for him, not after one that moved no version", async () => {
        await choice.plan({ kind: "pass" });
        expect(choice.disabled).toBe(false);

        sending.plan = { takenBack: null, version: 2 };
        await choice.plan({ kind: "pass" });

        expect(choice.disabled).toBe(true);
    });

    it("says a plan taken back for a moment, aloud too, and then nothing", async () => {
        sending.plan = { takenBack: "pass", version: 1 };

        await choice.plan(null);
        flushSync();

        expect(choice.sentence).toBe(words["bid.takenBack"]);
        expect(bidSentence()).toBe(words["bid.takenBack"]);
        vi.advanceTimersByTime(TAKEN_BACK_MILLISECONDS);
        flushSync();
        expect(choice.back).toBeNull();
        expect(bidSentence()).toBe("");
    });

    it("says „Weg“ as a step on his turn and as a plan ahead off it", async () => {
        const bar = seatedBar();
        sending.plan = { takenBack: "limit", version: 1 };

        choice.tapPass({ ...bar, onTurn: false }, { kind: "pass" });
        await vi.advanceTimersByTimeAsync(0);
        expect([choice.disabled, choice.back]).toEqual([false, "limit"]);

        choice.tapPass({ ...bar, onTurn: true }, { kind: "pass" });
        await vi.advanceTimersByTimeAsync(0);
        expect(choice.disabled).toBe(true);
    });

    it("says nothing for a plan the table refused", async () => {
        sending.plan = null;

        await choice.plan(null);

        expect(choice.back).toBeNull();
    });

    it("lets go of the scale, a pick and the word of a plan once his part in the auction ends", async () => {
        sending.plan = { takenBack: "limit", version: 1 };
        choice.toggleScale();
        choice.tap(WITHIN_HAND, 1);
        await choice.plan(null);

        watched.part = { ...watched.part, bar: null };
        flushSync();

        expect([choice.open, choice.picked, choice.back]).toEqual([false, null, null]);
    });
});
