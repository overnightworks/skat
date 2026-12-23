// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import type { KitWords } from "overnightworks-design";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import SkatAccountMenu from "#lib/ui/SkatAccountMenu.svelte";
import { fakeBrowser, forgetBrowser, gate, recordPosts, ROW_ID, settled } from "#lib/webPush.fixtures.ts";
import { ROW_KEY } from "#lib/webPush.svelte.ts";
import { LOGOUT_PATH } from "#lib/wire.ts";

let mounted: ReturnType<typeof mount> | undefined;

function openMenu(): void {
    mounted = mount(SkatAccountMenu, {
        target: document.body,
        props: { kitWords: {} as KitWords, onAccountOpen: () => undefined },
    });
    flushSync();
}

async function closeMenu(): Promise<void> {
    if (mounted !== undefined) await unmount(mounted);
    mounted = undefined;
}

// The kit draws the log-out as a form; a person's tap on its row submits it.
function logOut(): SubmitEvent {
    const event = new SubmitEvent("submit", { bubbles: true, cancelable: true });
    document.querySelector(`form[action="${LOGOUT_PATH}"]`)?.dispatchEvent(event);
    return event;
}

beforeEach(openMenu);

// As the back/forward cache brings a page back.
function showAgain(persisted: boolean): void {
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted }));
}

afterEach(async () => {
    await closeMenu();
    forgetBrowser();
    // The module outlives a case, and a page that posted takes no further submit.
    showAgain(true);
});

describe("signing out through the account menu", () => {
    it("posts once after the device is emptied, and swallows a second tap", async () => {
        const browser = fakeBrowser();
        const removal = gate();
        browser.at.delete = removal.hold;
        const posts = recordPosts();
        window.localStorage.setItem(ROW_KEY, ROW_ID);

        logOut();
        const again = logOut();
        await settled();
        expect(posts).toEqual([]);
        removal.open();
        await settled();
        // The page still stands while its post waits for the answer.
        const late = logOut();

        expect(again.defaultPrevented).toBe(true);
        expect(late.defaultPrevented).toBe(true);
        expect(posts).toEqual([{ path: LOGOUT_PATH, inDocument: true }]);
    });

    it.each([
        { shown: "comes back from the back/forward cache", persisted: true, swallowed: false },
        { shown: "is only shown for the first time", persisted: false, swallowed: true },
    ])("swallows a submit after the post: $swallowed once the page $shown", async ({ persisted, swallowed }) => {
        fakeBrowser();
        recordPosts();
        window.localStorage.setItem(ROW_KEY, ROW_ID);
        logOut();
        await settled();

        showAgain(persisted);

        expect(logOut().defaultPrevented).toBe(swallowed);
    });

    it("still posts once when the menu is taken away during the wait", async () => {
        const browser = fakeBrowser();
        const removal = gate();
        browser.at.delete = removal.hold;
        const posts = recordPosts();
        window.localStorage.setItem(ROW_KEY, ROW_ID);

        logOut();
        await closeMenu();
        removal.open();
        await settled();

        expect(posts).toEqual([{ path: LOGOUT_PATH, inDocument: true }]);
    });

    it("leaves the form of a device without push to the browser", () => {
        fakeBrowser();
        const posts = recordPosts();

        const event = logOut();

        expect(event.defaultPrevented).toBe(false);
        expect(posts).toEqual([]);
    });
});
