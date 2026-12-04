// @vitest-environment jsdom
// Under jsdom the module compiles as the page loads it, so the mark's state is read as the browser reads it.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThinkingMark } from "./thinking.svelte.ts";

const SECOND = 1000;

function thinkingFor(seconds: number): { stopped: null; thinking_seconds_left: number } {
    return { stopped: null, thinking_seconds_left: seconds };
}

describe("the mark of a thinking agent", () => {
    let mark: ThinkingMark;

    beforeEach(() => {
        vi.useFakeTimers();
        mark = new ThinkingMark();
    });

    afterEach(() => {
        mark.stop();
        vi.useRealTimers();
    });

    it("shows nothing before a statement", () => {
        expect(mark.shows).toBe(false);
    });

    it("shows from a statement of a running turn until its seconds have run out", () => {
        mark.take(thinkingFor(90));
        vi.advanceTimersByTime(90 * SECOND - 1);
        expect(mark.shows).toBe(true);

        vi.advanceTimersByTime(1);
        expect(mark.shows).toBe(false);
    });

    it("counts the statement of a later answer from its own seconds, though they are the same as the last", () => {
        mark.take(thinkingFor(120));
        vi.advanceTimersByTime(100 * SECOND);

        mark.take(thinkingFor(120));
        vi.advanceTimersByTime(100 * SECOND);
        expect(mark.shows).toBe(true);

        vi.advanceTimersByTime(20 * SECOND);
        expect(mark.shows).toBe(false);
    });

    it("shows again at a statement that follows seconds run out", () => {
        mark.take(thinkingFor(5));
        vi.advanceTimersByTime(5 * SECOND);

        mark.take(thinkingFor(5));

        expect(mark.shows).toBe(true);
    });

    it("keeps counting when the statement it counts is taken again", () => {
        const stated = thinkingFor(30);
        mark.take(stated);
        vi.advanceTimersByTime(20 * SECOND);

        mark.take(stated);
        vi.advanceTimersByTime(10 * SECOND);

        expect(mark.shows).toBe(false);
    });

    it("ends at once when the next answer states no running turn, and stays ended", () => {
        mark.take(thinkingFor(60));

        mark.take(null);
        expect(mark.shows).toBe(false);

        vi.advanceTimersByTime(60 * SECOND);
        expect(mark.shows).toBe(false);
    });

    it("counts no further once it is stopped", () => {
        mark.take(thinkingFor(60));

        mark.stop();

        expect(vi.getTimerCount()).toBe(0);
    });
});
