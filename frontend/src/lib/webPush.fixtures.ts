// A browser and Skat as the push switch meets them: what the browser keeps, what Skat answers, when a limit ends, and
// what a sign-out posts.
import { vi } from "vitest";
import { WEB_PUSH_KEY_PATH } from "#lib/wire.ts";

export const ENDPOINT = "https://push.example/send/one-device";
export const ROW_ID = "row-1";
export const SKAT_KEY = "skat-public-key";

/** A step of the browser or of Skat that a test holds up or breaks. */
export type Step = "permission" | "key" | "store" | "delete" | "subscription" | "subscribe" | "unsubscribe";
type Hold = () => Promise<void>;

export const never: Hold = () => new Promise<void>(() => undefined);
export const broken: Hold = () => Promise.reject(new Error("broken"));

/** Holds a step until the test lets it go. */
export function gate(): { readonly hold: Hold; readonly open: () => void; readonly reached: () => boolean } {
    const waiting: (() => void)[] = [];
    return {
        hold: () =>
            new Promise<void>((resolve) => {
                waiting.push(resolve);
            }),
        open: () => {
            for (const resolve of waiting) resolve();
        },
        reached: () => waiting.length > 0,
    };
}

/** Waits for everything the fakes have already answered: they answer in microtasks, which one turn outlasts. */
export const settled = (): Promise<void> => new Promise((resolve) => setTimeout(resolve));

// Grants the lock to one request after another; a request's signal ends only its waiting.
function fakeLocks(): LockManager {
    let tail: Promise<unknown> = Promise.resolve();
    const request = (_name: string, options: { signal: AbortSignal }, run: () => Promise<unknown>) => {
        const before = tail;
        const granted = new Promise<void>((resolve, reject) => {
            options.signal.addEventListener("abort", () => {
                reject(options.signal.reason as Error);
            });
            void before.then(() => {
                resolve();
            });
        });
        const result = granted.then(run);
        tail = before.then(() => result).catch(() => undefined);
        return result;
    };
    return { request } as unknown as LockManager;
}

export interface FakeBrowser {
    permission: NotificationPermission;
    /** What the person answers when the browser asks. */
    answer: NotificationPermission;
    subscribed: boolean;
    readonly at: Partial<Record<Step, Hold>>;
    readonly status: { key: number; store: number; delete: number };
    /** The question and every request to Skat, in their order. */
    readonly requests: string[];
    /** Those of them that go on once their page is gone. */
    readonly outliving: string[];
    /** The key each subscription was asked with. */
    readonly keys: unknown[];
    /** The workers the page registered. */
    readonly workers: string[];
    /** The pages the browser was told to load again. */
    reloads: number;
    /** Ends every limit of this length that runs. */
    end(milliseconds: number): void;
    /** Ends the limit of this length that began last. */
    endLast(milliseconds: number): void;
}

type At = (step: Step) => Promise<void>;

// Every limit the module sets runs until the test ends it.
function stubLimits(): Pick<FakeBrowser, "end" | "endLast"> {
    const limits: { milliseconds: number; end: () => void }[] = [];
    const ofLength = (milliseconds: number) => limits.filter((limit) => limit.milliseconds === milliseconds);
    vi.spyOn(AbortSignal, "timeout").mockImplementation((milliseconds) => {
        const controller = new AbortController();
        limits.push({
            milliseconds,
            end: () => {
                controller.abort(new DOMException("the limit ended", "TimeoutError"));
            },
        });
        return controller.signal;
    });
    return {
        end: (milliseconds) => {
            for (const limit of ofLength(milliseconds)) limit.end();
        },
        endLast: (milliseconds) => {
            ofLength(milliseconds).at(-1)?.end();
        },
    };
}

function fakePushManager(browser: FakeBrowser, at: At) {
    const subscription = {
        toJSON: () => ({ endpoint: ENDPOINT }),
        unsubscribe: async () => {
            await at("unsubscribe");
            browser.subscribed = false;
            return true;
        },
    };
    return {
        getSubscription: async () => {
            await at("subscription");
            return browser.subscribed ? subscription : null;
        },
        subscribe: async (options: PushSubscriptionOptionsInit) => {
            await at("subscribe");
            browser.keys.push(options.applicationServerKey);
            browser.subscribed = true;
            return subscription;
        },
    };
}

// A browser without `window.pushManager` keeps its push manager on a worker's registration.
function stubWorker(browser: FakeBrowser, pushManager: ReturnType<typeof fakePushManager>): void {
    const registration = { pushManager };
    vi.stubGlobal("PushManager", {});
    Object.defineProperty(navigator, "serviceWorker", {
        configurable: true,
        value: {
            getRegistration: () => Promise.resolve(browser.workers.length > 0 ? registration : undefined),
            register: (path: string) => {
                browser.workers.push(path);
                return Promise.resolve(registration);
            },
            ready: Promise.resolve(registration),
        },
    });
}

function stubPermission(browser: FakeBrowser, at: At): void {
    vi.stubGlobal("Notification", {
        get permission() {
            return browser.permission;
        },
        requestPermission: async () => {
            browser.requests.push("ASK");
            await at("permission");
            browser.permission = browser.answer;
            return browser.answer;
        },
    });
}

// Which of Skat's routes a request reaches.
function skatStep(path: string, method: string): keyof FakeBrowser["status"] {
    if (path === WEB_PUSH_KEY_PATH) return "key";
    return method === "PUT" ? "store" : "delete";
}

function stubSkat(browser: FakeBrowser, at: At): void {
    vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
        const method = init?.method ?? "GET";
        browser.requests.push(`${method} ${path}`);
        if (init?.keepalive === true) browser.outliving.push(`${method} ${path}`);
        const step = skatStep(path, method);
        await at(step);
        const status = browser.status[step];
        if (status === 204) return new Response(null, { status });
        return Response.json(step === "key" ? { key: SKAT_KEY } : { id: ROW_ID }, { status });
    });
}

/** What the browser says of its device: WebKit's `standalone` is false on a page outside the Home Screen. */
export function stubDevice(device: { readonly standalone?: boolean; readonly maxTouchPoints: number }): void {
    for (const [name, value] of Object.entries(device)) {
        Object.defineProperty(navigator, name, { configurable: true, value });
    }
}

/** `throughWorker`: a browser that subscribes through a worker, as every one does that has no `window.pushManager`. */
export function fakeBrowser({ throughWorker = false } = {}): FakeBrowser {
    const browser: FakeBrowser = {
        permission: "default",
        answer: "granted",
        subscribed: false,
        at: {},
        status: { key: 200, store: 200, delete: 204 },
        requests: [],
        outliving: [],
        keys: [],
        workers: [],
        reloads: 0,
        ...stubLimits(),
    };
    const at: At = async (step) => {
        await browser.at[step]?.();
    };
    const pushManager = fakePushManager(browser, at);
    if (throughWorker) {
        stubWorker(browser, pushManager);
    } else {
        vi.stubGlobal("pushManager", pushManager);
    }
    stubPermission(browser, at);
    Object.defineProperty(navigator, "locks", { configurable: true, value: fakeLocks() });
    vi.stubGlobal("location", {
        href: "https://skat.example/",
        // A browser says within the call that the page is being left.
        reload: () => {
            browser.reloads += 1;
            window.dispatchEvent(new Event("beforeunload"));
        },
    });
    stubSkat(browser, at);
    return browser;
}

/** Stands in for the browser's form post, which jsdom lacks: what was posted where, and from inside the document. */
export function recordPosts(): { readonly path: string; readonly inDocument: boolean }[] {
    const posts: { path: string; inDocument: boolean }[] = [];
    vi.spyOn(HTMLFormElement.prototype, "submit").mockImplementation(function (this: HTMLFormElement) {
        posts.push({ path: new URL(this.action).pathname, inDocument: this.isConnected });
    });
    return posts;
}

export function forgetBrowser(): void {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    Reflect.deleteProperty(navigator, "locks");
    Reflect.deleteProperty(navigator, "serviceWorker");
    Reflect.deleteProperty(navigator, "standalone");
    Reflect.deleteProperty(navigator, "maxTouchPoints");
    window.localStorage.clear();
    document.body.replaceChildren();
}
