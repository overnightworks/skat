import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { auctionEnded, auctionWon, resetAuctionWon } from "./auctionWon.svelte.ts";

beforeEach(() => {
    vi.useFakeTimers();
});

afterEach(() => {
    resetAuctionWon();
    vi.useRealTimers();
});

describe("what a page saw of the auction's end", () => {
    it("shows the end as a moment that goes by itself", () => {
        expect(auctionWon.now).toBe(false);

        auctionEnded();
        expect(auctionWon.now).toBe(true);

        vi.advanceTimersByTime(2499);
        expect(auctionWon.now).toBe(true);
        vi.advanceTimersByTime(1);
        expect(auctionWon.now).toBe(false);
    });

    it("is gone at once on a reset, and its timer does not bring it back", () => {
        auctionEnded();

        resetAuctionWon();
        expect(auctionWon.now).toBe(false);

        auctionEnded();
        resetAuctionWon();
        vi.advanceTimersByTime(5000);
        expect(auctionWon.now).toBe(false);
    });

    it("starts the moment anew when a second end comes before the first has gone", () => {
        auctionEnded();
        vi.advanceTimersByTime(2000);

        auctionEnded();
        vi.advanceTimersByTime(2000);

        expect(auctionWon.now).toBe(true);
        vi.advanceTimersByTime(500);
        expect(auctionWon.now).toBe(false);
    });
});
