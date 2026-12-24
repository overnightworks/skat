// The switch for push while Skat is closed. The device keeps the person's choice and Skat's row of its subscription,
// and one function, align, brings browser and server in line with the choice. The switch never shows the choice: it
// shows whether this device can ring.
import {
    type KeyAnswer,
    SERVICE_WORKER_PATH,
    type SubscriptionAnswer,
    WEB_PUSH_KEY_PATH,
    WEB_PUSH_SUBSCRIPTIONS_PATH,
} from "#lib/wire.ts";
import { fetchOrNull, fetchSigningInAgain } from "../routes/(start)/tables.ts";

// The only code that reads or writes these two keys.
export const WANTED_KEY = "skat.webPush.wanted";
export const ROW_KEY = "skat.webPush.row";

// The runs that change the device's push, on, off and visit, go one after another over every tab.
const LOCK = "skat.webPush";
const RUN_LIMIT_MILLISECONDS = 10_000;
// Emptying the device after a failed tap or at a sign-out.
const EMPTY_LIMIT_MILLISECONDS = 2_000;
const LOOK_LIMIT_MILLISECONDS = 2_000;
// How long a failed tap waits to hear that its page is being left.
const LEAVING_LIMIT_MILLISECONDS = 1_000;
const REMOVED_STATUS = 204;
const UNKNOWN_STATUS = 404;

type Ask = typeof fetchOrNull;

// Skat answered and said no, an ended session among it: the tap has failed, whatever the page does next.
class Refused extends Error {}

/** Why the switch takes no tap: the person has denied notifications, or this browser has no push, which an iPhone or
 * iPad gets outside the Home Screen alone.
 */
export type PushBlock = "denied" | "homeScreen" | "browser";

/** What the switch shows. */
export interface PushSwitch {
    /** Whether this device can ring. */
    readonly on: boolean;
    readonly busy: boolean;
    readonly failed: boolean;
    readonly blocked: PushBlock | false;
}

// `on` is null until a run has looked at the browser.
const shown: { on: boolean | null; busy: boolean; failed: boolean; blocked: PushBlock | false } = $state({
    on: null,
    busy: false,
    failed: false,
    blocked: false,
});
// A sign-out has begun.
let signingOut = false;
// This page holds the log-out form and posts it itself.
let posting = false;

// A run goes through the sign-in again when its session has ended, but not once a sign-out has begun: the reload would
// take the place of the sign-out's post.
const reloadsInRun = (): boolean => !signingOut;
const askInRun: Ask = (path, init) => fetchSigningInAgain(path, init, reloadsInRun);

// A storage that refuses to be read holds nothing.
function held(key: string): string | null {
    try {
        return window.localStorage.getItem(key);
    } catch {
        return null;
    }
}

// A call's frame has no switch.
function framed(): boolean {
    return window.self !== window.top;
}

// Why this browser has no push, where it lacks notifications or a push manager. `standalone` is WebKit's own, and of
// its devices the touch ones alone get push from the Home Screen: an iPad calls itself a Mac but has touch points.
function lacking(): "homeScreen" | "browser" | undefined {
    const pushes = window.pushManager !== undefined || ("serviceWorker" in navigator && "PushManager" in window);
    if ("Notification" in window && pushes) return undefined;
    return navigator.standalone === false && navigator.maxTouchPoints > 0 ? "homeScreen" : "browser";
}

// The work's answer, or the end of the limit: nothing of a run follows its limit.
async function within<Answer>(signal: AbortSignal, work: Promise<Answer>): Promise<Answer> {
    signal.throwIfAborted();
    const over = new Promise<never>((_resolve, reject) => {
        signal.addEventListener("abort", () => {
            reject(signal.reason as Error);
        });
    });
    return Promise.race([work, over]);
}

function alone<Answer>(run: (signal: AbortSignal) => Promise<Answer>): Promise<Answer> {
    const signal = AbortSignal.timeout(RUN_LIMIT_MILLISECONDS);
    return navigator.locks.request(LOCK, { signal }, () => run(signal));
}

// The window's own push manager first: a subscription made through it outlives the worker's registration, which a
// browser may drop.
async function pushManager(): Promise<PushManager | undefined> {
    return window.pushManager ?? (await navigator.serviceWorker.getRegistration())?.pushManager;
}

async function subscription(): Promise<PushSubscription | null> {
    return (await (await pushManager())?.getSubscription()) ?? null;
}

async function answerOf<Answer>(signal: AbortSignal, path: string, init?: RequestInit): Promise<Answer> {
    const session = { ended: false };
    const reloads = (): boolean => {
        session.ended = true;
        return reloadsInRun();
    };
    const answer = await within(signal, fetchSigningInAgain(path, init, reloads));
    if (session.ended || answer?.ok === false) throw new Refused(`Skat refused ${path}`);
    if (answer === null) throw new Error(`Skat did not answer ${path}`);
    return within(signal, answer.json() as Promise<Answer>);
}

async function store(signal: AbortSignal, subscribed: PushSubscription): Promise<void> {
    const { id } = await answerOf<SubscriptionAnswer>(signal, WEB_PUSH_SUBSCRIPTIONS_PATH, {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(subscribed),
    });
    window.localStorage.setItem(ROW_KEY, id);
}

async function deleteRow(signal: AbortSignal, ask: Ask): Promise<void> {
    const id = held(ROW_KEY);
    if (id === null) return;
    // It outlives the page, which a sign-out leaves.
    const path = `${WEB_PUSH_SUBSCRIPTIONS_PATH}/${encodeURIComponent(id)}`;
    const answer = await within(signal, ask(path, { method: "DELETE", keepalive: true }));
    if (answer?.status === REMOVED_STATUS || answer?.status === UNKNOWN_STATUS) window.localStorage.removeItem(ROW_KEY);
}

async function unsubscribe(signal: AbortSignal): Promise<void> {
    const subscribed = await within(signal, subscription());
    if (subscribed !== null) await within(signal, subscribed.unsubscribe());
}

// Forgets the choice, then both halves at once: neither waits for the other, and either alone stops the ringing.
async function remove(signal: AbortSignal, ask: Ask): Promise<void> {
    window.localStorage.removeItem(WANTED_KEY);
    await Promise.allSettled([deleteRow(signal, ask), unsubscribe(signal)]);
}

// Removing is safe beside any run, and what it leaves behind the next visit removes.
async function empty(ask: Ask): Promise<void> {
    await remove(AbortSignal.timeout(EMPTY_LIMIT_MILLISECONDS), ask).catch(() => undefined);
}

// A device that wants push, may ring and is subscribed is stored; any other is emptied.
async function align(signal: AbortSignal): Promise<void> {
    const subscribed = Notification.permission === "granted" ? await within(signal, subscription()) : null;
    // The choice is read last, right before the store: a sign-out or an off that cleared it meanwhile wins.
    if (subscribed !== null && held(WANTED_KEY) !== null) await store(signal, subscribed);
    else await remove(signal, askInRun);
}

async function subscribe(signal: AbortSignal): Promise<void> {
    const { key } = await answerOf<KeyAnswer>(signal, WEB_PUSH_KEY_PATH);
    let manager = window.pushManager;
    if (manager === undefined) {
        await within(signal, navigator.serviceWorker.register(SERVICE_WORKER_PATH));
        manager = (await within(signal, navigator.serviceWorker.ready)).pushManager;
    }
    await within(signal, manager.subscribe({ userVisibleOnly: true, applicationServerKey: key }));
}

// Skat's row is kept and the browser holds a subscription. A browser that does not answer in time counts as holding
// one, so the switch never says off while the device may ring.
async function canRing(): Promise<boolean> {
    if (held(ROW_KEY) === null) return false;
    const signal = AbortSignal.timeout(LOOK_LIMIT_MILLISECONDS);
    return within(signal, subscription()).then(
        (subscribed) => subscribed !== null,
        () => true,
    );
}

// The sentence of a failure stands where the switch differs from what was wanted: a tap's wish, or the choice as a
// visit found it. A visit leaves it on a switch that was off and stays off, so opening the panel keeps it.
async function show(wanted: boolean, after: "tap" | "visit"): Promise<void> {
    const on = await canRing();
    shown.failed = on !== wanted || (after === "visit" && shown.on !== true && !on && shown.failed);
    shown.on = on;
    shown.blocked = Notification.permission === "denied" && "denied";
}

// Whether the page has said that it is being left, or says so within the limit: a browser may drop what a page asks
// for first and say so only afterwards.
async function isLeft(leaving: AbortSignal): Promise<boolean> {
    if (!leaving.aborted) {
        const said = new Promise<void>((resolve) => {
            leaving.addEventListener("abort", () => {
                resolve();
            });
        });
        await within(AbortSignal.timeout(LEAVING_LIMIT_MILLISECONDS), said).catch(() => undefined);
    }
    return leaving.aborted;
}

/** What the switch shows, or undefined where there is no switch. */
export function pushSwitch(): PushSwitch | undefined {
    if (framed()) return undefined;
    const lacks = lacking();
    if (lacks !== undefined) return { on: false, busy: false, failed: false, blocked: lacks };
    // Until a run has looked, a remembered row shows as on.
    return { ...shown, on: shown.on ?? held(ROW_KEY) !== null };
}

export async function turnPushOn(): Promise<void> {
    // Asked before anything is awaited: a browser may answer only to the tap itself.
    const permission = await Notification.requestPermission();
    if (permission !== "granted") {
        shown.failed = false;
        shown.blocked = permission === "denied" && "denied";
        return;
    }
    shown.busy = true;
    // A page that is being left drops what it still asks for. That is no failed tap: the choice stays and the next
    // visit finishes it. Not every browser says both `beforeunload` and `pagehide`.
    const leaving = new AbortController();
    const leave = (): void => {
        leaving.abort();
    };
    window.addEventListener("beforeunload", leave);
    window.addEventListener("pagehide", leave);
    try {
        await alone(async (signal) => {
            window.localStorage.setItem(WANTED_KEY, "1");
            await subscribe(signal);
            await align(signal);
        });
    } catch (error) {
        // A refusal is not asked whether the page is left: the reload into the sign-in says so itself.
        if (error instanceof Refused || !(await isLeft(leaving.signal))) await empty(askInRun);
    }
    window.removeEventListener("beforeunload", leave);
    window.removeEventListener("pagehide", leave);
    await show(true, "tap");
    shown.busy = false;
}

export async function turnPushOff(): Promise<void> {
    window.localStorage.removeItem(WANTED_KEY);
    shown.busy = true;
    // A limit that ended while another tab held the lock leaves the removal to the next visit.
    await alone((signal) => remove(signal, askInRun)).catch(() => undefined);
    await show(false, "tap");
    shown.busy = false;
}

/** At each load of a signed-in page and each opening of the panel: it never asks, registers or subscribes. */
export async function visitPush(): Promise<void> {
    if (framed() || lacking() !== undefined) return;
    const found = await alone(async (signal) => {
        const wanted = held(WANTED_KEY) !== null;
        // A store that fails leaves everything as it was.
        await align(signal).catch(() => undefined);
        return wanted;
    }).catch(() => undefined);
    if (found !== undefined) await show(found, "visit");
}

// The back/forward cache brings back a page that had posted its sign-out, with the module as it was.
function releaseSignOut(shownAgain: PageTransitionEvent): void {
    if (!shownAgain.persisted) return;
    signingOut = false;
    posting = false;
}

/**
 * Takes the account menu's log-out form: a device that holds push is emptied first, without the lock and without the
 * sign-in's reload, which would cancel the post, and then the form is posted whatever happened.
 */
export function signOut(event: SubmitEvent): void {
    if (posting) {
        event.preventDefault();
        return;
    }
    // Ahead of the look at the device: a first tap may still wait for the lock, with neither key written.
    signingOut = true;
    window.addEventListener("pageshow", releaseSignOut);
    if (held(WANTED_KEY) === null && held(ROW_KEY) === null) return;
    event.preventDefault();
    posting = true;
    const form = event.target as HTMLFormElement;
    void empty(fetchOrNull).then(() => {
        // The menu that held the form may be gone by now, and a form outside the document is not submitted.
        const post = form.cloneNode() as HTMLFormElement;
        document.body.append(post);
        // The page stands until the post is answered, and a second post would find the session already gone.
        post.submit();
    });
}
