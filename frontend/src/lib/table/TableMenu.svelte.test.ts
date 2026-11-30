// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import TableMenu from "#lib/table/TableMenu.svelte";

describe("the menu of the lamp look", () => {
    let mounted: ReturnType<typeof mount> | undefined;
    let stood = 0;

    beforeEach(() => {
        stood = 0;
        mounted = mount(TableMenu, {
            target: document.body,
            props: {
                seated: true,
                handRuns: false,
                onstand: () => {
                    stood += 1;
                },
            },
        });
        flushSync();
        (document.querySelector("button.menu-key") as HTMLButtonElement).click();
        flushSync();
    });

    afterEach(async () => {
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
    });

    it("stands the person up and closes its panel on the tap of the stand-up row when no hand runs", () => {
        (document.querySelector(".row.stand") as HTMLButtonElement).click();
        flushSync();

        expect([stood, document.querySelector(".menu-panel")]).toEqual([1, null]);
    });

    it("closes its panel on a press outside of it", () => {
        document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
        flushSync();

        expect(document.querySelector(".menu-panel")).toBeNull();
    });
});
