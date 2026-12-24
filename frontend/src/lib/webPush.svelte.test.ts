// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
    broken,
    ENDPOINT,
    fakeBrowser,
    forgetBrowser,
    gate,
    never,
    recordPosts,
    ROW_ID,
    settled,
    SKAT_KEY,
    stubDevice,
    type FakeBrowser,
    type Step,
} from "#lib/webPush.fixtures.ts";
import { SERVICE_WORKER_PATH, WEB_PUSH_KEY_PATH, WEB_PUSH_SUBSCRIPTIONS_PATH } from "#lib/wire.ts";

const RUN_LIMIT = 10_000;
const SHORT_LIMIT = 2_000;
const LEAVING_LIMIT = 1_000;
const ASK_KEY = `GET ${WEB_PUSH_KEY_PATH}`;
const STORE = `PUT ${WEB_PUSH_SUBSCRIPTIONS_PATH}`;
const REMOVE = `DELETE ${WEB_PUSH_SUBSCRIPTIONS_PATH}/${ROW_ID}`;

type Module = typeof import("#lib/webPush.svelte.ts");
type PushBlock = import("#lib/webPush.svelte.ts").PushBlock;

// Each load is a page of its own; two share the browser as two tabs do.
async function openPage(): Promise<Module> {
    vi.resetModules();
    return import("#lib/webPush.svelte.ts");
}

interface Kept {
    readonly choice: boolean;
    readonly subscribed: boolean;
    readonly row: boolean;
}

function keep(page: Module, browser: FakeBrowser, { choice, subscribed, row }: Kept): void {
    browser.permission = "granted";
    browser.subscribed = subscribed;
    if (choice) window.localStorage.setItem(page.WANTED_KEY, "1");
    if (row) window.localStorage.setItem(page.ROW_KEY, ROW_ID);
}

const chosen = (page: Module): boolean => window.localStorage.getItem(page.WANTED_KEY) !== null;

async function turnedOn(): Promise<{ browser: FakeBrowser; page: Module }> {
    const browser = fakeBrowser();
    const page = await openPage();
    await page.turnPushOn();
    browser.requests.length = 0;
    return { browser, page };
}

// Signs out through a form as the account menu draws it.
function signOutThrough(page: Module): SubmitEvent {
    const form = document.createElement("form");
    form.method = "post";
    form.action = "/logout";
    form.addEventListener("submit", page.signOut);
    document.body.append(form);
    const event = new SubmitEvent("submit", { bubbles: true, cancelable: true });
    form.dispatchEvent(event);
    return event;
}

afterEach(forgetBrowser);

describe("turning push on", () => {
    it("asks the permission before any request, stores the subscription and shows the switch on", async () => {
        const browser = fakeBrowser();
        const page = await openPage();

        await page.turnPushOn();

        expect(browser.requests).toEqual(["ASK", ASK_KEY, STORE]);
        expect(browser.keys).toEqual([SKAT_KEY]);
        expect(page.pushSwitch()).toEqual({ on: true, busy: false, failed: false, blocked: false });
        expect(window.localStorage.getItem(page.ROW_KEY)).toBe(ROW_ID);
        expect(chosen(page)).toBe(true);
    });

    it.each([
        { browserKind: "its own push manager", throughWorker: false, workers: [] },
        { browserKind: "a worker", throughWorker: true, workers: [SERVICE_WORKER_PATH] },
    ])("subscribes through $browserKind with Skat's key", async ({ throughWorker, workers }) => {
        const browser = fakeBrowser({ throughWorker });
        const page = await openPage();

        await page.turnPushOn();

        expect(browser.workers).toEqual(workers);
        expect(browser.keys).toEqual([SKAT_KEY]);
        expect(page.pushSwitch()?.on).toBe(true);
    });

    it.each([
        { answer: "default" as const, blocked: false },
        { answer: "denied" as const, blocked: "denied" },
    ])("does nothing more when the question ends with $answer", async ({ answer, blocked }) => {
        const browser = fakeBrowser();
        browser.answer = answer;
        const page = await openPage();

        await page.turnPushOn();

        expect(browser.requests).toEqual(["ASK"]);
        expect(page.pushSwitch()).toEqual({ on: false, busy: false, failed: false, blocked });
        expect(chosen(page)).toBe(false);
    });

    it("is busy only once the question is answered", async () => {
        const browser = fakeBrowser();
        const question = gate();
        const store = gate();
        browser.at.permission = question.hold;
        browser.at.store = store.hold;
        const page = await openPage();

        const tap = page.turnPushOn();
        expect(page.pushSwitch()?.busy).toBe(false);
        question.open();
        await settled();
        expect(page.pushSwitch()?.busy).toBe(true);
        store.open();
        await tap;

        expect(page.pushSwitch()?.busy).toBe(false);
    });

    it.each<{ failure: string; arrange: (browser: FakeBrowser) => void }>([
        { failure: "the key is not answered", arrange: (browser) => (browser.status.key = 500) },
        { failure: "the browser refuses to subscribe", arrange: (browser) => (browser.at.subscribe = broken) },
        { failure: "Skat refuses the subscription", arrange: (browser) => (browser.status.store = 422) },
        { failure: "Skat cannot be reached", arrange: (browser) => (browser.at.store = broken) },
        {
            failure: "the storage keeps nothing",
            arrange: () => {
                vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
                    throw new DOMException("full", "QuotaExceededError");
                });
            },
        },
        {
            failure: "the storage is blocked",
            arrange: () => {
                for (const method of ["getItem", "setItem", "removeItem"] as const) {
                    vi.spyOn(Storage.prototype, method).mockImplementation(() => {
                        throw new DOMException("blocked", "SecurityError");
                    });
                }
            },
        },
    ])("shows the switch off with its failure and keeps nothing when $failure", async ({ arrange }) => {
        const browser = fakeBrowser();
        arrange(browser);
        const page = await openPage();

        const tap = page.turnPushOn();
        await settled();
        // The page stays: a failure Skat did not answer waits out the word that it is being left.
        browser.end(LEAVING_LIMIT);
        await tap;

        expect(page.pushSwitch()).toMatchObject({ on: false, busy: false, failed: true });
        expect(browser.subscribed).toBe(false);
        vi.restoreAllMocks();
        expect(chosen(page)).toBe(false);
    });

    it.each(["key", "store"] as const)(
        "empties the device and goes to the sign-in when the %s is answered that the session has ended",
        async (step) => {
            const browser = fakeBrowser();
            browser.status[step] = 401;
            const page = await openPage();

            await page.turnPushOn();

            expect(browser.reloads).toBe(1);
            expect(page.pushSwitch()).toMatchObject({ on: false, busy: false, failed: true });
            expect(chosen(page)).toBe(false);
            expect(browser.subscribed).toBe(false);
        },
    );

    it.each([
        { word: "beforeunload", said: "before" },
        { word: "beforeunload", said: "after" },
        { word: "pagehide", said: "after" },
    ])(
        "leaves a tap to the next visit when its page says $word $said the request is dropped",
        async ({ word, said }) => {
            const browser = fakeBrowser();
            const store = gate();
            // A browser drops what a left page still asks for.
            browser.at.store = () => store.hold().then(broken);
            const page = await openPage();
            const tap = page.turnPushOn();
            await settled();
            const say = () => window.dispatchEvent(new Event(word));

            if (said === "before") say();
            store.open();
            await settled();
            if (said === "after") {
                expect(page.pushSwitch()?.busy).toBe(true);
                say();
            }
            await tap;

            expect(chosen(page)).toBe(true);
            expect(browser.subscribed).toBe(true);
            Object.assign(browser.at, { store: undefined });
            const next = await openPage();
            await next.visitPush();
            expect(next.pushSwitch()).toEqual({ on: true, busy: false, failed: false, blocked: false });
            expect(browser.requests).toEqual(["ASK", ASK_KEY, STORE, STORE]);
        },
    );

    it("lets a subscription that arrives after its limit reach nobody", async () => {
        const browser = fakeBrowser();
        const subscribing = gate();
        browser.at.subscribe = subscribing.hold;
        const page = await openPage();

        const tap = page.turnPushOn();
        await settled();
        browser.end(RUN_LIMIT);
        await settled();
        browser.end(LEAVING_LIMIT);
        await tap;
        subscribing.open();
        await settled();

        expect(browser.requests).toEqual(["ASK", ASK_KEY]);
        expect(page.pushSwitch()).toMatchObject({ on: false, failed: true });
        expect(chosen(page)).toBe(false);
    });

    it("leads two taps to one row", async () => {
        const browser = fakeBrowser();
        const page = await openPage();

        await Promise.all([page.turnPushOn(), page.turnPushOn()]);

        expect(window.localStorage.getItem(page.ROW_KEY)).toBe(ROW_ID);
        expect(page.pushSwitch()).toMatchObject({ on: true, busy: false, failed: false });
        expect(browser.requests.filter((request) => request === REMOVE)).toEqual([]);
    });
});

describe("turning push off", () => {
    it("clears the choice at once, removes the row and unsubscribes", async () => {
        const { browser, page } = await turnedOn();

        const tap = page.turnPushOff();
        expect(chosen(page)).toBe(false);
        expect(page.pushSwitch()?.busy).toBe(true);
        await tap;

        expect(browser.requests).toEqual([REMOVE]);
        expect(browser.subscribed).toBe(false);
        expect(page.pushSwitch()).toEqual({ on: false, busy: false, failed: false, blocked: false });
    });

    // A row can be gone before its removal: the push service ended it, or a newer device took its place.
    it.each([204, 404])("forgets the row once Skat answers its removal with %i", async (status) => {
        const { browser, page } = await turnedOn();
        browser.status.delete = status;

        await page.turnPushOff();

        expect(window.localStorage.getItem(page.ROW_KEY)).toBeNull();
    });

    it.each<{
        failure: string;
        holds: Partial<Record<Step, () => Promise<void>>>;
        shown: { on: boolean; failed: boolean };
        rowKept: boolean;
    }>([
        {
            failure: "the unsubscribe is rejected",
            holds: { unsubscribe: broken },
            shown: { on: false, failed: false },
            rowKept: false,
        },
        {
            failure: "the row cannot be removed",
            holds: { delete: broken },
            shown: { on: false, failed: false },
            rowKept: true,
        },
        {
            failure: "both halves fail",
            holds: { delete: broken, unsubscribe: broken },
            shown: { on: true, failed: true },
            rowKept: true,
        },
    ])("shows whether the device can still ring when $failure", async ({ holds, shown, rowKept }) => {
        const { browser, page } = await turnedOn();
        Object.assign(browser.at, holds);

        await page.turnPushOff();

        expect(page.pushSwitch()).toMatchObject(shown);
        expect(window.localStorage.getItem(page.ROW_KEY) !== null).toBe(rowKept);
    });

    it("counts a browser that does not answer as holding its subscription", async () => {
        const { browser, page } = await turnedOn();
        browser.at.delete = broken;
        browser.at.subscription = never;

        const tap = page.turnPushOff();
        await settled();
        browser.end(RUN_LIMIT);
        await settled();
        browser.end(SHORT_LIMIT);
        await tap;

        expect(page.pushSwitch()).toMatchObject({ on: true, failed: true });
    });

    it("stands while a visit still stores", async () => {
        const { browser, page } = await turnedOn();
        const store = gate();
        browser.at.store = store.hold;

        const visit = page.visitPush();
        await settled();
        const tap = page.turnPushOff();
        store.open();
        await Promise.all([visit, tap]);

        expect(browser.requests).toEqual([STORE, REMOVE]);
        expect(browser.subscribed).toBe(false);
        expect(page.pushSwitch()).toMatchObject({ on: false, failed: false });
    });

    it("leaves the row to the next visit when another tab holds the lock past its limit", async () => {
        const { browser, page } = await turnedOn();
        const other = await openPage();
        browser.at.store = never;
        void other.visitPush();
        await settled();

        const tap = page.turnPushOff();
        browser.endLast(RUN_LIMIT);
        await tap;

        expect(chosen(page)).toBe(false);
        expect(page.pushSwitch()).toMatchObject({ on: true, busy: false, failed: true });
    });
});

describe("a visit", () => {
    it.each<{
        found: string;
        kept: Kept;
        permission?: NotificationPermission;
        requests: string[];
        shown: { on: boolean; failed: boolean; blocked?: PushBlock | false };
        subscribed: boolean;
    }>([
        {
            found: "a device that never chose push",
            kept: { choice: false, subscribed: false, row: false },
            requests: [],
            shown: { on: false, failed: false },
            subscribed: false,
        },
        {
            found: "push turned on",
            kept: { choice: true, subscribed: true, row: true },
            requests: [STORE],
            shown: { on: true, failed: false },
            subscribed: true,
        },
        {
            found: "a tap whose page closed before Skat answered",
            kept: { choice: true, subscribed: true, row: false },
            requests: [STORE],
            shown: { on: true, failed: false },
            subscribed: true,
        },
        {
            found: "a subscription the browser dropped",
            kept: { choice: true, subscribed: false, row: true },
            requests: [REMOVE],
            shown: { on: false, failed: true },
            subscribed: false,
        },
        {
            found: "a tap whose page closed before the subscription",
            kept: { choice: true, subscribed: false, row: false },
            requests: [],
            shown: { on: false, failed: true },
            subscribed: false,
        },
        {
            found: "a sign-out cut short",
            kept: { choice: false, subscribed: true, row: true },
            requests: [REMOVE],
            shown: { on: false, failed: false },
            subscribed: false,
        },
        {
            found: "a subscription without a choice",
            kept: { choice: false, subscribed: true, row: false },
            requests: [],
            shown: { on: false, failed: false },
            subscribed: false,
        },
        {
            found: "a row whose removal failed",
            kept: { choice: false, subscribed: false, row: true },
            requests: [REMOVE],
            shown: { on: false, failed: false },
            subscribed: false,
        },
        {
            found: "a permission the person reset",
            kept: { choice: true, subscribed: true, row: true },
            permission: "default",
            requests: [REMOVE],
            shown: { on: false, failed: true },
            subscribed: false,
        },
        {
            found: "a permission the person denied",
            kept: { choice: false, subscribed: false, row: false },
            permission: "denied",
            requests: [],
            shown: { on: false, failed: false, blocked: "denied" },
            subscribed: false,
        },
    ])(
        "brings Skat and the browser in line after $found",
        async ({ kept, permission, requests, shown, subscribed }) => {
            const browser = fakeBrowser();
            const page = await openPage();
            keep(page, browser, kept);
            browser.permission = permission ?? "granted";

            await page.visitPush();

            expect(browser.requests).toEqual(requests);
            expect(browser.subscribed).toBe(subscribed);
            expect(page.pushSwitch()).toMatchObject(shown);
            expect(chosen(page)).toBe(shown.on);
        },
    );

    it("registers no worker in a browser that reaches push through one", async () => {
        const browser = fakeBrowser({ throughWorker: true });
        const page = await openPage();
        keep(page, browser, { choice: true, subscribed: false, row: false });

        await page.visitPush();

        expect(browser.workers).toEqual([]);
        expect(page.pushSwitch()).toMatchObject({ on: false, failed: true });
    });

    it("shows the remembered row as on before the browser has answered", async () => {
        const browser = fakeBrowser();
        const page = await openPage();
        keep(page, browser, { choice: true, subscribed: true, row: true });

        expect(page.pushSwitch()?.on).toBe(true);
    });

    it("leaves everything as it was when Skat cannot store", async () => {
        const browser = fakeBrowser();
        const page = await openPage();
        keep(page, browser, { choice: true, subscribed: true, row: true });
        browser.status.store = 500;

        await page.visitPush();

        expect(page.pushSwitch()).toMatchObject({ on: true, failed: false });
        expect(browser.subscribed).toBe(true);
        expect(chosen(page)).toBe(true);
    });

    it("keeps the sentence of an unfinished tap when the panel opens", async () => {
        const browser = fakeBrowser();
        const page = await openPage();
        keep(page, browser, { choice: true, subscribed: false, row: false });

        await page.visitPush();
        await page.visitPush();

        expect(page.pushSwitch()).toMatchObject({ on: false, failed: true });
    });

    it("shows nothing when another tab holds the lock past its limit", async () => {
        const browser = fakeBrowser();
        const first = await openPage();
        const second = await openPage();
        keep(first, browser, { choice: true, subscribed: true, row: true });
        browser.at.store = never;
        void first.visitPush();
        await settled();

        const visit = second.visitPush();
        browser.endLast(RUN_LIMIT);
        await visit;

        expect(browser.requests).toEqual([STORE]);
        expect(second.pushSwitch()).toMatchObject({ on: true, failed: false });
    });

    it("goes to the sign-in when the session has ended", async () => {
        const browser = fakeBrowser();
        const page = await openPage();
        keep(page, browser, { choice: true, subscribed: true, row: true });
        browser.status.store = 401;

        await page.visitPush();

        expect(browser.reloads).toBe(1);
    });
});

describe("after an operation that left the device subscribed", () => {
    it.each<{ operation: string; leave: (page: Module, browser: FakeBrowser) => Promise<void> }>([
        {
            operation: "a failed on",
            leave: async (page, browser) => {
                browser.status.store = 500;
                browser.at.unsubscribe = broken;
                await page.turnPushOn();
            },
        },
        {
            operation: "a failed off",
            leave: async (page, browser) => {
                await page.turnPushOn();
                Object.assign(browser.at, { delete: broken, unsubscribe: broken });
                await page.turnPushOff();
            },
        },
        {
            operation: "a sign-out cut at its limit",
            leave: async (page, browser) => {
                recordPosts();
                await page.turnPushOn();
                Object.assign(browser.at, { delete: never, unsubscribe: never });
                signOutThrough(page);
                await settled();
                browser.end(SHORT_LIMIT);
                await settled();
            },
        },
    ])("stores nothing at the next visit after $operation", async ({ leave }) => {
        const browser = fakeBrowser();
        const before = await openPage();
        await leave(before, browser);
        Object.assign(browser.at, { delete: undefined, unsubscribe: undefined });
        browser.status.store = 200;
        browser.requests.length = 0;
        const page = await openPage();

        await page.visitPush();

        expect(browser.requests).not.toContain(STORE);
        expect(browser.subscribed).toBe(false);
        expect(page.pushSwitch()?.on).toBe(false);
    });
});

describe("signing out", () => {
    it("leaves the form of a device that holds no push alone", async () => {
        const browser = fakeBrowser();
        const page = await openPage();

        const event = signOutThrough(page);

        expect(event.defaultPrevented).toBe(false);
        expect(browser.requests).toEqual([]);
    });

    it.each<{ step: Step; stores: number }>([
        { step: "subscribe", stores: 0 },
        // The wait between the subscription and the store: the choice is read after it.
        { step: "subscription", stores: 0 },
        { step: "store", stores: 1 },
    ])("while on waits for the $step leaves no subscription and no choice", async ({ step, stores }) => {
        const browser = fakeBrowser();
        const held = gate();
        browser.at[step] = held.hold;
        const posts = recordPosts();
        const page = await openPage();
        const tap = page.turnPushOn();
        await settled();
        expect(held.reached()).toBe(true);

        signOutThrough(page);
        await settled();
        // Only the calls already waiting stay held; whatever follows them is answered at once.
        Object.assign(browser.at, { [step]: undefined });
        held.open();
        await tap;

        expect(browser.requests.filter((request) => request === STORE)).toHaveLength(stores);
        expect(browser.subscribed).toBe(false);
        expect(chosen(page)).toBe(false);
        expect(posts).toHaveLength(1);
        expect(page.pushSwitch()?.on).toBe(false);
    });

    it("sends the removal while the unsubscribe hangs and another run holds the lock, and ends at its limit", async () => {
        const { browser, page } = await turnedOn();
        const posts = recordPosts();
        browser.at.store = never;
        void page.visitPush();
        await settled();
        browser.at.unsubscribe = never;
        browser.requests.length = 0;

        signOutThrough(page);
        await settled();

        expect(browser.requests).toEqual([REMOVE]);
        // The limit leaves the page while Skat has not answered yet.
        expect(browser.outliving).toEqual([REMOVE]);
        expect(posts).toEqual([]);
        browser.end(SHORT_LIMIT);
        await settled();
        expect(posts).toEqual([{ path: "/logout", inDocument: true }]);
    });

    it("never reloads for a session that has ended, and posts", async () => {
        const { browser, page } = await turnedOn();
        const posts = recordPosts();
        browser.status.delete = 401;

        signOutThrough(page);
        await settled();

        expect(browser.reloads).toBe(0);
        expect(posts).toHaveLength(1);
    });

    it("does not reload for a tap whose session ends once the sign-out has begun", async () => {
        const browser = fakeBrowser();
        const store = gate();
        browser.at.store = store.hold;
        browser.status.store = 401;
        recordPosts();
        const page = await openPage();
        const tap = page.turnPushOn();
        await settled();

        signOutThrough(page);
        await settled();
        store.open();
        await tap;

        expect(browser.reloads).toBe(0);
    });

    it("does not reload for a first tap that still waits for the lock when the device signs out", async () => {
        const browser = fakeBrowser();
        const looking = gate();
        browser.at.subscription = looking.hold;
        browser.status.key = 401;
        const other = await openPage();
        const page = await openPage();
        // Another tab's off holds the lock, and the tap has written neither choice nor row yet.
        const off = other.turnPushOff();
        const tap = page.turnPushOn();
        await settled();

        const event = signOutThrough(page);
        browser.at.subscription = undefined;
        looking.open();
        await Promise.all([off, tap]);

        expect(event.defaultPrevented).toBe(false);
        expect(browser.requests).toEqual(["ASK", ASK_KEY]);
        expect(browser.reloads).toBe(0);
    });

    it("reloads again for an ended session once the back/forward cache brings the page back", async () => {
        const browser = fakeBrowser();
        browser.status.key = 401;
        const page = await openPage();
        signOutThrough(page);
        window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));

        await page.turnPushOn();

        expect(browser.reloads).toBe(1);
    });
});

describe("where no push can be had", () => {
    it.each<{ place: string; arrange: () => void }>([
        { place: "in a call's frame", arrange: () => vi.stubGlobal("top", {}) },
        {
            place: "in the frame of a browser without push",
            arrange: () => {
                vi.stubGlobal("top", {});
                vi.stubGlobal("pushManager", undefined);
            },
        },
    ])("shows no switch and visits nothing $place", async ({ arrange }) => {
        const browser = fakeBrowser();
        arrange();
        const page = await openPage();
        window.localStorage.setItem(page.ROW_KEY, ROW_ID);

        await page.visitPush();

        expect(page.pushSwitch()).toBeUndefined();
        expect(browser.requests).toEqual([]);
    });

    const noPushManager = (): void => {
        vi.stubGlobal("pushManager", undefined);
    };

    it.each<{ browserKind: string; blocked: PushBlock; arrange: () => void }>([
        {
            browserKind: "an iPhone outside the Home Screen",
            blocked: "homeScreen",
            arrange: () => {
                noPushManager();
                stubDevice({ standalone: false, maxTouchPoints: 5 });
            },
        },
        {
            browserKind: "an iPhone outside the Home Screen without notifications",
            blocked: "homeScreen",
            arrange: () => {
                Reflect.deleteProperty(window, "Notification");
                stubDevice({ standalone: false, maxTouchPoints: 5 });
            },
        },
        {
            browserKind: "a Mac without push",
            blocked: "browser",
            arrange: () => {
                noPushManager();
                stubDevice({ standalone: false, maxTouchPoints: 0 });
            },
        },
        {
            browserKind: "an iPhone's Home Screen app without push",
            blocked: "browser",
            arrange: () => {
                noPushManager();
                stubDevice({ standalone: true, maxTouchPoints: 5 });
            },
        },
        {
            browserKind: "a touch browser that knows no Home Screen and no notifications",
            blocked: "browser",
            arrange: () => {
                Reflect.deleteProperty(window, "Notification");
                stubDevice({ maxTouchPoints: 5 });
            },
        },
    ])("greys the switch and visits nothing in $browserKind", async ({ blocked, arrange }) => {
        const browser = fakeBrowser();
        arrange();
        const page = await openPage();
        window.localStorage.setItem(page.WANTED_KEY, "1");
        window.localStorage.setItem(page.ROW_KEY, ROW_ID);

        await page.visitPush();

        expect(page.pushSwitch()).toEqual({ on: false, busy: false, failed: false, blocked });
        expect(browser.requests).toEqual([]);
        expect(browser.workers).toEqual([]);
        expect(window.localStorage.getItem(page.ROW_KEY)).toBe(ROW_ID);
        expect(chosen(page)).toBe(true);
    });

    it("still empties the device at a sign-out in a call's frame", async () => {
        const { browser, page } = await turnedOn();
        const posts = recordPosts();
        vi.stubGlobal("top", {});

        signOutThrough(page);
        await settled();

        expect(browser.requests).toEqual([REMOVE]);
        expect(browser.subscribed).toBe(false);
        expect(posts).toHaveLength(1);
    });
});

// The endpoint is what Skat rings, so what is stored is what the browser gave.
describe("the stored subscription", () => {
    it("is what the browser says about it", async () => {
        const bodies: unknown[] = [];
        fakeBrowser();
        const answered = window.fetch.bind(window);
        vi.stubGlobal("fetch", (path: string, init?: RequestInit) => {
            if (init?.method === "PUT") bodies.push(JSON.parse(init.body as string));
            return answered(path, init);
        });
        const page = await openPage();

        await page.turnPushOn();

        expect(bodies).toEqual([{ endpoint: ENDPOINT }]);
    });
});
