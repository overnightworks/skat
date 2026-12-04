// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import type { ScaleValue } from "#lib/bidBar.ts";
import { BidChoice, HOLD_MILLISECONDS } from "./bidChoice.svelte.ts";
import type { AuctionIntents } from "./intents.ts";
import { fillsWhileHeld, scaleKeyHandlers } from "./scaleKeys.ts";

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

describe("the scale's keys", () => {
    let stopped: () => void;
    let bid: BidChoice;
    let key: HTMLButtonElement;
    let scrolled: Mock<HTMLElement["scrollIntoView"]>;

    beforeEach(() => {
        vi.useFakeTimers();
        const send: AuctionIntents = { step: () => Promise.resolve(true), plan: () => Promise.resolve(null) };
        stopped = $effect.root(() => {
            bid = new BidChoice(
                () => ({ bar: null, passed: null, version: 1, strip: null, standingMark: null }),
                () => send,
            );
        });
        key = document.createElement("button");
        scrolled = vi.fn();
        key.scrollIntoView = scrolled;
    });

    afterEach(() => {
        stopped();
        vi.useRealTimers();
    });

    function focusWith(focusVisible: boolean): void {
        vi.spyOn(key, "matches").mockReturnValue(focusVisible);
        const event = new FocusEvent("focus");
        Object.defineProperty(event, "currentTarget", { value: key });
        scaleKeyHandlers(bid, WITHIN_HAND).onfocus?.(event as never);
    }

    it("fills the ring in the time the hold takes", () => {
        fillsWhileHeld(key);

        expect(key.style.getPropertyValue("--hold-time")).toBe(`${String(HOLD_MILLISECONDS)}ms`);
    });

    it("moves a keyboard's value to the middle", () => {
        focusWith(true);

        expect(scrolled).toHaveBeenCalledWith({ block: "nearest", inline: "center" });
    });

    it("leaves a pointer's press under the finger", () => {
        focusWith(false);

        expect(scrolled).not.toHaveBeenCalled();
    });

    it("holds a value above his cards from the press until the finger leaves", () => {
        const handlers = scaleKeyHandlers(bid, ABOVE_HAND);
        handlers.onpointerdown?.(new PointerEvent("pointerdown") as never);
        expect(bid.held).toBe(ABOVE_HAND.value);

        handlers.onpointerleave?.(new PointerEvent("pointerleave") as never);

        expect(bid.held).toBeNull();
    });

    it.each(["onpointerup", "onpointercancel"] as const)("ends the hold on %s", (name) => {
        const handlers = scaleKeyHandlers(bid, ABOVE_HAND);
        handlers.onpointerdown?.(new PointerEvent("pointerdown") as never);

        handlers[name]?.(new PointerEvent("pointer") as never);

        expect(bid.held).toBeNull();
    });

    it.each([
        { name: "a keyboard's press", presses: 0, picked: ABOVE_HAND.value },
        { name: "a pointer's click", presses: 1, picked: null },
    ])("picks a value above his cards on $name as the tap counts its presses", ({ presses, picked }) => {
        scaleKeyHandlers(bid, ABOVE_HAND).onclick?.({ detail: presses } as never);

        expect(bid.picked).toBe(picked);
    });
});
