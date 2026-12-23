// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { forgetPopover, stubPopover, stubResizeObserver } from "#lib/table/panel.fixtures.ts";
import SoundButton from "#lib/table/SoundButton.svelte";
import { type FakeBrowser, fakeBrowser, forgetBrowser, gate, ROW_ID, settled } from "#lib/webPush.fixtures.ts";
import { ROW_KEY, WANTED_KEY } from "#lib/webPush.svelte.ts";
import { WEB_PUSH_SUBSCRIPTIONS_PATH } from "#lib/wire.ts";
import { words } from "#lib/words.ts";

let mounted: ReturnType<typeof mount> | undefined;

beforeEach(() => {
    stubResizeObserver();
    stubPopover();
});

afterEach(async () => {
    if (mounted !== undefined) await unmount(mounted);
    mounted = undefined;
    forgetPopover();
    forgetBrowser();
});

describe("the push switch behind the speaker key", () => {
    // Opens the panel on a device that can ring.
    async function openPanel(): Promise<FakeBrowser> {
        const browser = fakeBrowser();
        browser.permission = "granted";
        browser.subscribed = true;
        window.localStorage.setItem(WANTED_KEY, "1");
        window.localStorage.setItem(ROW_KEY, ROW_ID);
        mounted = mount(SoundButton, { target: document.body, props: { place: "bar" } });
        flushSync();

        (document.querySelector("button.sound-button") as HTMLButtonElement).click();
        await settled();
        return browser;
    }

    it("visits when the panel opens", async () => {
        const browser = await openPanel();

        expect(browser.requests).toEqual([`PUT ${WEB_PUSH_SUBSCRIPTIONS_PATH}`]);
    });

    it("says to wait and takes no tap while a tap runs", async () => {
        const browser = await openPanel();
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
