import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// A variable, so TypeScript does not take the plain script into the program of the page's modules.
const workerScript = "../../static/service-worker.js";
const SKAT = "https://skat.example";

// The worker is a plain script whose only door is `self`, so the double records what it asks of the browser.
class BrowserDouble {
    readonly listeners = new Map<string, (event: unknown) => void>();
    readonly shown: { title: string; options: NotificationOptions }[] = [];
    readonly opened: string[] = [];
    readonly focused: string[] = [];
    readonly location = { origin: SKAT };
    windows: string[] = [];
    skippedWaiting = false;
    private searched: unknown;

    addEventListener(type: string, listener: (event: unknown) => void): void {
        this.listeners.set(type, listener);
    }

    skipWaiting(): Promise<void> {
        this.skippedWaiting = true;
        return Promise.resolve();
    }

    registration = {
        showNotification: async (title: string, options: NotificationOptions): Promise<void> => {
            // Recorded a task later, so only work the worker hands to `waitUntil` counts.
            await new Promise((resolve) => setTimeout(resolve));
            this.shown.push({ title, options });
        },
    };

    clients = {
        // A worker just registered controls no open window, so a browser lists one only when asked for those too.
        matchAll: (query: { type: string; includeUncontrolled?: boolean }) => {
            const listed = query.type === "window" && query.includeUncontrolled === true ? this.windows : [];
            return Promise.resolve(
                listed.map((url) => ({
                    url,
                    focus: () => {
                        this.focused.push(url);
                        return Promise.resolve();
                    },
                })),
            );
        },
        openWindow: (address: string): Promise<null> => {
            this.opened.push(address);
            return Promise.resolve(null);
        },
    };

    async raise(type: string, event: object): Promise<void> {
        const listener = this.listeners.get(type);
        if (listener === undefined) throw new Error(`the worker listens to no ${type}`);
        const waited: Promise<unknown>[] = [];
        listener({ ...event, waitUntil: (work: Promise<unknown>) => waited.push(work) });
        await Promise.all(waited);
    }

    push(notification: object): Promise<void> {
        return this.raise("push", { data: { json: () => ({ web_push: 8030, notification }) } });
    }

    async tap(navigate: string): Promise<boolean> {
        let closed = false;
        const close = () => (closed = true);
        await this.raise("notificationclick", { notification: { close, data: { navigate } } });
        return closed;
    }
}

let browser: BrowserDouble;

beforeEach(async () => {
    browser = new BrowserDouble();
    vi.stubGlobal("self", browser);
    vi.resetModules();
    await import(workerScript);
});

afterEach(() => {
    vi.unstubAllGlobals();
});

describe("Skat's service worker", () => {
    it("takes over at once as a new version", async () => {
        await browser.raise("install", {});

        expect(browser.skippedWaiting).toBe(true);
    });

    it("answers no request", () => {
        expect(browser.listeners.has("fetch")).toBe(false);
    });

    it.each([
        { case: "without data of its own", own: {} },
        { case: "beside data of its own", own: { data: { table: "a" } } },
    ])("shows a push with every member and keeps its address $case", async ({ own }) => {
        await browser.push({ title: "Skat", body: "Du bist dran.", tag: "turn", navigate: SKAT, ...own });

        expect(browser.shown).toEqual([
            {
                title: "Skat",
                options: { body: "Du bist dran.", tag: "turn", navigate: SKAT, data: { navigate: SKAT, ...own } },
            },
        ]);
    });

    it.each([
        {
            case: "focuses the open window at its address",
            navigate: `${SKAT}/t/a`,
            windows: [`${SKAT}/`, `${SKAT}/t/a`],
            focused: [`${SKAT}/t/a`],
            opened: [],
        },
        {
            case: "opens its address when no window is at it",
            navigate: `${SKAT}/t/a`,
            windows: [`${SKAT}/`],
            focused: [],
            opened: [`${SKAT}/t/a`],
        },
        {
            case: "opens Skat's start page for an address outside Skat",
            navigate: `${SKAT}.evil/x`,
            windows: [],
            focused: [],
            opened: [`${SKAT}/`],
        },
    ])("closes a tapped notification and $case", async ({ navigate, windows, focused, opened }) => {
        browser.windows = windows;

        expect(await browser.tap(navigate)).toBe(true);

        expect({ focused: browser.focused, opened: browser.opened }).toEqual({ focused, opened });
    });
});
