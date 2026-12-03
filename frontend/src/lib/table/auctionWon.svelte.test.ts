import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WON_MOMENT_MILLISECONDS, auctionEnded, auctionWon, resetAuctionWon } from "./auctionWon.svelte.ts";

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

        vi.advanceTimersByTime(WON_MOMENT_MILLISECONDS - 1);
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
        vi.advanceTimersByTime(2 * WON_MOMENT_MILLISECONDS);
        expect(auctionWon.now).toBe(false);
    });

    it("starts the moment anew when a second end comes before the first has gone", () => {
        auctionEnded();
        vi.advanceTimersByTime(WON_MOMENT_MILLISECONDS * 0.8);

        auctionEnded();
        vi.advanceTimersByTime(WON_MOMENT_MILLISECONDS * 0.8);

        expect(auctionWon.now).toBe(true);
        vi.advanceTimersByTime(WON_MOMENT_MILLISECONDS * 0.2);
        expect(auctionWon.now).toBe(false);
    });
});
