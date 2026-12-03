// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import { closeOnAnyTap } from "./closeOnAnyTap.ts";

function tapOn(type: string): { event: Event; reached: ReturnType<typeof vi.fn> } {
    const reached = vi.fn();
    document.addEventListener(type, reached);
    const event = new Event(type, { bubbles: true, cancelable: true });
    document.body.dispatchEvent(event);
    document.removeEventListener(type, reached);
    return { event, reached };
}

describe("closeOnAnyTap", () => {
    it("closes at the click that ends a tap and keeps every tap of it from the page", () => {
        const close = vi.fn();
        const stop = closeOnAnyTap(close)(document.body) as () => void;

        const down = tapOn("pointerdown");
        const up = tapOn("pointerup");
        expect(close).not.toHaveBeenCalled();
        const click = tapOn("click");

        expect(close).toHaveBeenCalledOnce();
        for (const { event, reached } of [down, up, click]) {
            expect(reached).not.toHaveBeenCalled();
            expect(event.defaultPrevented).toBe(true);
        }
        stop();
    });

    it("lets the taps reach the page again once it is off the page", () => {
        const close = vi.fn();
        const stop = closeOnAnyTap(close)(document.body) as () => void;
        stop();

        const click = tapOn("click");

        expect(click.reached).toHaveBeenCalledOnce();
        expect(close).not.toHaveBeenCalled();
    });
});
