// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { forgetPopover, stubPopover, stubResizeObserver } from "#lib/table/panel.fixtures.ts";
import SoundButton from "#lib/table/SoundButton.svelte";
import {
    type FakeBrowser,
    fakeBrowser,
    forgetBrowser,
    gate,
    ROW_ID,
    settled,
    stubDevice,
} from "#lib/webPush.fixtures.ts";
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
    async function openThePanel(): Promise<void> {
        mounted = mount(SoundButton, { target: document.body, props: { place: "bar" } });
        flushSync();

        (document.querySelector("button.sound-button") as HTMLButtonElement).click();
        await settled();
    }

    const pushRow = (): HTMLElement | undefined =>
        [...document.querySelectorAll<HTMLElement>(".sound-row")].find((each) =>
            each.textContent.includes(words["sound.push"]),
        );

    // Opens the panel on a device that can ring.
    async function openPanel(): Promise<FakeBrowser> {
        const browser = fakeBrowser();
        browser.permission = "granted";
        browser.subscribed = true;
        window.localStorage.setItem(WANTED_KEY, "1");
        window.localStorage.setItem(ROW_KEY, ROW_ID);
        await openThePanel();
        return browser;
    }

    it("visits when the panel opens", async () => {
        const browser = await openPanel();

        expect(browser.requests).toEqual([`PUT ${WEB_PUSH_SUBSCRIPTIONS_PATH}`]);
    });

    it("says to wait and takes no tap while a tap runs", async () => {
        const browser = await openPanel();
        const row = pushRow() as HTMLElement;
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

    it.each([
        {
            browserKind: "an iPhone outside the Home Screen",
            maxTouchPoints: 5,
            sentence: "sound.pushNeedsHomeScreen" as const,
        },
        { browserKind: "a Mac without push", maxTouchPoints: 0, sentence: "sound.pushUnsupported" as const },
    ])("stands greyed with its reason and takes no tap in $browserKind", async ({ maxTouchPoints, sentence }) => {
        const browser = fakeBrowser();
        vi.stubGlobal("pushManager", undefined);
        stubDevice({ standalone: false, maxTouchPoints });
        await openThePanel();
        const row = pushRow();
        const box = row?.querySelector<HTMLInputElement>("input[role=switch]");

        box?.click();
        flushSync();
        await settled();

        expect(row?.querySelector("[role=status]")?.textContent).toBe(words[sentence]);
        expect(box?.getAttribute("aria-disabled")).toBe("true");
        expect(box?.disabled).toBe(false);
        expect(box?.checked).toBe(false);
        expect(browser.requests).toEqual([]);
    });

    it("is absent in a call's frame, also where push is missing", async () => {
        fakeBrowser();
        vi.stubGlobal("pushManager", undefined);
        vi.stubGlobal("top", {});

        await openThePanel();

        expect(document.querySelectorAll(".sound-row").length).toBeGreaterThan(0);
        expect(pushRow()).toBeUndefined();
    });
});
