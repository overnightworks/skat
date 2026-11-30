import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TwoTap } from "./twoTap.svelte.ts";

const ARMED_MILLISECONDS = 3000;

describe("the two-tap key", () => {
    let confirmed = 0;
    let arms = true;
    let key: TwoTap;

    beforeEach(() => {
        vi.useFakeTimers();
        confirmed = 0;
        arms = true;
        key = new TwoTap(
            () => {
                confirmed += 1;
            },
            () => arms,
        );
    });

    afterEach(() => {
        key.disarm();
        vi.useRealTimers();
    });

    it("arms on the first tap and confirms on the second", () => {
        key.tap();
        expect(key.armed).toBe(true);
        expect(confirmed).toBe(0);

        key.tap();
        expect(key.armed).toBe(false);
        expect(confirmed).toBe(1);
    });

    it("disarms when its time runs out, so the next tap arms again", () => {
        key.tap();
        vi.advanceTimersByTime(ARMED_MILLISECONDS);
        expect(key.armed).toBe(false);

        key.tap();
        expect(key.armed).toBe(true);
        expect(confirmed).toBe(0);
    });

    it("stays armed until its time is up", () => {
        key.tap();
        vi.advanceTimersByTime(ARMED_MILLISECONDS - 1);

        expect(key.armed).toBe(true);
    });

    it("disarms when told, as a press elsewhere does", () => {
        key.tap();
        key.disarm();
        key.tap();

        expect(confirmed).toBe(0);
        expect(key.armed).toBe(true);
    });

    it("confirms on the first tap where it does not arm", () => {
        arms = false;

        key.tap();

        expect(confirmed).toBe(1);
        expect(key.armed).toBe(false);
    });
});
