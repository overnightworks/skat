import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DecidingTrick } from "#lib/closingHand.ts";
import { resetResultMoment, resultAppeared, resultGone, resultMoment, stillTrickShown } from "./resultMoment.svelte.ts";

const DECIDING: DecidingTrick = {
    ordinal: 3,
    declarerWon: true,
    trick: { number: 7, cards: [], taker: null, points: null, side: "none" },
};

beforeEach(() => {
    vi.useFakeTimers();
});

afterEach(() => {
    resetResultMoment();
    vi.useRealTimers();
});

describe("what a page saw of the result", () => {
    it("counts the result that appeared and says its sentence for a moment only", () => {
        resultAppeared(3);
        expect(resultMoment).toMatchObject({ counted: 3, said: 3 });

        vi.advanceTimersByTime(3999);
        expect(resultMoment.said).toBe(3);
        vi.advanceTimersByTime(1);
        expect(resultMoment).toMatchObject({ counted: 3, said: null });
    });

    it("lets a later result take the moment over from the earlier one", () => {
        resultAppeared(3);
        vi.advanceTimersByTime(3000);

        resultAppeared(4);
        vi.advanceTimersByTime(3000);

        expect(resultMoment).toMatchObject({ counted: 4, said: 4 });
    });

    it("forgets the fresh result when the table shows none, and its sentence with it", () => {
        resultAppeared(3);

        resultGone();

        expect(resultMoment).toMatchObject({ counted: null, said: null });
    });

    it("keeps the deciding trick until the page resets", () => {
        stillTrickShown(DECIDING);
        resultGone();
        expect(resultMoment.still).toEqual(DECIDING);

        resetResultMoment();
        expect(resultMoment.still).toBeNull();
    });
});
