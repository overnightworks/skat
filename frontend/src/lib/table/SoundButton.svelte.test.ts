// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SoundButton from "#lib/table/SoundButton.svelte";
import { fakeBrowser, forgetBrowser, gate, ROW_ID, settled } from "#lib/webPush.fixtures.ts";
import { ROW_KEY, WANTED_KEY } from "#lib/webPush.svelte.ts";
import { WEB_PUSH_SUBSCRIPTIONS_PATH } from "#lib/wire.ts";
import { words } from "#lib/words.ts";

let mounted: ReturnType<typeof mount> | undefined;

beforeEach(() => {
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe(): void {
                return undefined;
            }

            disconnect(): void {
                return undefined;
            }
        },
    );
    // jsdom draws no popover: the panel only has to be told to show.
    HTMLElement.prototype.showPopover = () => undefined;
});

afterEach(async () => {
    if (mounted !== undefined) await unmount(mounted);
    mounted = undefined;
    Reflect.deleteProperty(HTMLElement.prototype, "showPopover");
    forgetBrowser();
});

describe("the push switch behind the speaker key", () => {
    it("visits when the panel opens, and says to wait and takes no tap while a tap runs", async () => {
        const browser = fakeBrowser();
        browser.permission = "granted";
        browser.subscribed = true;
        window.localStorage.setItem(WANTED_KEY, "1");
        window.localStorage.setItem(ROW_KEY, ROW_ID);
        mounted = mount(SoundButton, { target: document.body, props: { place: "bar" } });
        flushSync();

        (document.querySelector("button.sound-button") as HTMLButtonElement).click();
        await settled();

        expect(browser.requests).toEqual([`PUT ${WEB_PUSH_SUBSCRIPTIONS_PATH}`]);

        const row = [...document.querySelectorAll(".sound-row")].find((each) =>
            each.textContent.includes(words["sound.push"]),
        ) as HTMLElement;
        const box = row.querySelector("input[role=switch]") as HTMLInputElement;
        const removal = gate();
        browser.at.delete = removal.hold;
        box.click();
        flushSync();

        expect(row.querySelector("[role=status]")?.textContent).toBe(words["sound.pushWorking"]);
        expect(box.getAttribute("aria-disabled")).toBe("true");

        await settled();
        removal.open();
        await settled();
    });
});
