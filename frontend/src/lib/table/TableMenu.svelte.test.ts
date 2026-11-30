// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";
import TableMenu from "./TableMenu.svelte";

describe("the menu of a look that draws the whole table", () => {
    let mounted: ReturnType<typeof mount> | undefined;

    afterEach(() => {
        if (mounted !== undefined) void unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
    });

    function show(): HTMLButtonElement {
        mounted = mount(TableMenu, {
            target: document.body,
            props: { seated: true, handRuns: false, onstand: vi.fn() },
        });
        flushSync();
        const key = document.querySelector<HTMLButtonElement>(".menu-key");
        if (key === null) throw new Error("the menu has no key");
        return key;
    }

    function open(key: HTMLButtonElement): void {
        key.click();
        flushSync();
    }

    const panel = (): Element | null => document.querySelector(".menu-panel");

    it("closes its panel on Escape", () => {
        open(show());

        window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
        flushSync();

        expect(panel()).toBeNull();
    });

    it("keeps its panel on any other key", () => {
        open(show());

        window.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
        flushSync();

        expect(panel()).not.toBeNull();
    });

    it("closes its panel on a press outside it", () => {
        open(show());

        document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
        flushSync();

        expect(panel()).toBeNull();
    });
});
