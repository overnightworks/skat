// The worker runs in no page, so the end-to-end run measures none of it: this drives its listeners as a browser does.
import { afterEach, describe, expect, it, vi } from "vitest";

const ORIGIN = "https://skat.example";
// Named apart from its import: the worker is written for another global than the page's, which the type check of the
// page's code must not read it against.
const WORKER = "../../static/service-worker.js";

interface Shown {
    readonly title: string;
    readonly options: NotificationOptions;
}

interface Extendable {
    waitUntil?: (work: Promise<unknown>) => void;
}

// Each case starts the worker anew against a browser that holds the windows `open`, none of them controlled by it.
async function startWorker(open: readonly string[] = []) {
    const listeners = new Map<string, (event: Extendable) => unknown>();
    const done = { tookOver: false, shown: [] as Shown[], focused: [] as string[], opened: [] as string[] };
    vi.stubGlobal("self", {
        location: { origin: ORIGIN },
        addEventListener: (type: string, listener: (event: Extendable) => unknown) => {
            listeners.set(type, listener);
        },
        skipWaiting: () => {
            done.tookOver = true;
            return Promise.resolve();
        },
        registration: {
            showNotification: (title: string, options: NotificationOptions) => {
                done.shown.push({ title, options });
                return Promise.resolve();
            },
        },
        clients: {
            matchAll: ({ type, includeUncontrolled }: { type: string; includeUncontrolled: boolean }) =>
                Promise.resolve(
                    (type === "window" && includeUncontrolled ? open : []).map((url) => ({
                        url,
                        focus: () => {
                            done.focused.push(url);
                            return Promise.resolve();
                        },
                    })),
                ),
            openWindow: (url: string) => {
                done.opened.push(url);
                return Promise.resolve();
            },
        },
    });
    vi.resetModules();
    await import(/* @vite-ignore */ WORKER);
    const dispatch = async (type: string, event: object): Promise<void> => {
        let work: Promise<unknown> | undefined;
        const listener = listeners.get(type);
        await listener?.({
            ...event,
            waitUntil: (extended: Promise<unknown>) => {
                work = extended;
            },
        });
        await work;
    };
    return { done, dispatch };
}

afterEach(() => {
    vi.unstubAllGlobals();
});

describe("Skat's worker", () => {
    it("takes over without waiting for the windows of the old one", async () => {
        const { done, dispatch } = await startWorker();

        await dispatch("install", {});

        expect(done.tookOver).toBe(true);
    });

    it("shows a pushed notification with the address a tap reads", async () => {
        const { done, dispatch } = await startWorker();
        const navigate = `${ORIGIN}/table`;
        const notification = { title: "Skat", body: "Your turn", navigate, data: { table: 7 } };

        await dispatch("push", { data: { json: () => ({ notification }) } });

        expect(done.shown).toEqual([
            {
                title: "Skat",
                options: { body: "Your turn", navigate, data: { navigate, data: { table: 7 } } },
            },
        ]);
    });

    it.each([
        { tap: "an address a window shows", navigate: `${ORIGIN}/table`, open: [`${ORIGIN}/table`], to: "focused" },
        { tap: "an address no window shows", navigate: `${ORIGIN}/table`, open: [`${ORIGIN}/lobby`], to: "opened" },
    ])("focuses or opens on $tap", async ({ navigate, open, to }) => {
        const { done, dispatch } = await startWorker(open);
        let closed = false;

        await dispatch("notificationclick", {
            notification: {
                data: { navigate },
                close: () => {
                    closed = true;
                },
            },
        });

        expect(closed).toBe(true);
        expect([done.focused, done.opened]).toEqual(to === "focused" ? [[navigate], []] : [[], [navigate]]);
    });

    it.each([
        { address: "another origin", navigate: "https://elsewhere.example/table" },
        { address: "none", navigate: undefined },
    ])("leads a tap whose address is $address to Skat's start page", async ({ navigate }) => {
        const { done, dispatch } = await startWorker();

        await dispatch("notificationclick", { notification: { data: { navigate }, close: () => undefined } });

        expect(done.opened).toEqual([`${ORIGIN}/`]);
    });
});
