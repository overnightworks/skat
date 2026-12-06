import {
    AUTH_SESSION_PATH,
    AUTH_START_PATH,
    CALL_MODE,
    MODE_QUERY_NAME,
    NO_ACCESS_PATH,
    RETURN_PATH_QUERY_NAME,
    TABLE_ID_PATTERN,
    TABLE_PAGE_PREFIX,
} from "./wire.ts";

export const WATCH_INTERVAL_MILLISECONDS = 500;
export const RECHECK_INTERVAL_MILLISECONDS = 2_000;
export const RECHECK_DURATION_MILLISECONDS = 3 * 60 * 1_000;

const WINDOW_NAME = "skat-sign-in";
const WINDOW_FEATURES = "popup";
// webauth's session probe answers this for a session its gate admits, and the gate's 401 otherwise.
const SIGNED_IN_STATUS = 204;
const TABLE_RETURN = new RegExp(`^${TABLE_PAGE_PREFIX}(${TABLE_ID_PATTERN})(?:[?#]|$)`);

/** What the frame shows: the sign-in face, the same with its notice, the waiting face, the blocked window, or the refusal. */
export type CallSignInView = "signed-out" | "unfinished" | "signing-in" | "window-blocked" | "no-access";

/** The separate window; reading `location` throws while it shows another origin. */
export interface SignInWindow {
    readonly closed: boolean;
    readonly location: { readonly pathname: string };
    close(): void;
}

export interface CallSignInHost {
    open(address: string, name: string, features: string): SignInWindow | null;
    replace(address: string): void;
    fetchStatus(path: string): Promise<number>;
    /** Calls `callback` every `milliseconds` until the returned function is called. */
    every(callback: () => void | Promise<void>, milliseconds: number): () => void;
}

export interface CallSignIn {
    logIn(): void;
    recheck(): void;
    stop: () => void;
}

/** The id of the table the page was asked to return to, or null for anything that is not one. */
export function tableIdFromSearch(search: string): string | null {
    const next = new URLSearchParams(search).get(RETURN_PATH_QUERY_NAME);
    return next?.match(TABLE_RETURN)?.[1] ?? null;
}

export function tablePath(tableId: string): string {
    return `${TABLE_PAGE_PREFIX}${tableId}`;
}

export function signInAddress(tableId: string): string {
    return `${AUTH_START_PATH}?${RETURN_PATH_QUERY_NAME}=${encodeURIComponent(tablePath(tableId))}`;
}

/** Whether a page address's query asks for the call mode; the server judges a return path by the same rule. */
export function isCallMode(search: string): boolean {
    return new URLSearchParams(search).getAll(MODE_QUERY_NAME).includes(CALL_MODE);
}

function callTableAddress(tableId: string): string {
    return `${tablePath(tableId)}?${MODE_QUERY_NAME}=${CALL_MODE}`;
}

function addressOf(popup: SignInWindow): string | null {
    try {
        return popup.location.pathname;
    } catch {
        return null;
    }
}

const RECHECK_ASKS = RECHECK_DURATION_MILLISECONDS / RECHECK_INTERVAL_MILLISECONDS;

// One sign-in's collaborators and what it remembers: the rounds that make an earlier watch or re-check stale, the
// timers to cancel and the window that is open.
type SignInSession = {
    tableId: string;
    host: CallSignInHost;
    show: (view: CallSignInView) => void;
    round: number;
    recheckRound: number;
    cancelTimers: (() => void)[];
    cancelRecheck: () => void;
    openWindow: SignInWindow | null;
};

function endRound(session: SignInSession): number {
    for (const cancel of session.cancelTimers) {
        cancel();
    }
    session.cancelTimers = [];
    session.cancelRecheck();
    session.openWindow = null;
    session.round += 1;
    session.recheckRound += 1;
    return session.round;
}

async function isSignedIn(host: CallSignInHost): Promise<boolean> {
    try {
        return (await host.fetchStatus(AUTH_SESSION_PATH)) === SIGNED_IN_STATUS;
    } catch {
        return false;
    }
}

/** Ends only an earlier re-check; a live window's watch keeps running beside it. */
function recheck(session: SignInSession): void {
    session.cancelRecheck();
    session.recheckRound += 1;
    const own = session.recheckRound;
    let asked = 0;
    const cancel = session.host.every(async () => {
        asked += 1;
        if (asked >= RECHECK_ASKS) {
            cancel();
        }
        if ((await isSignedIn(session.host)) && own === session.recheckRound) {
            session.openWindow?.close();
            endRound(session);
            session.host.replace(callTableAddress(session.tableId));
        }
    }, RECHECK_INTERVAL_MILLISECONDS);
    session.cancelRecheck = cancel;
}

async function popupClosed(session: SignInSession, own: number): Promise<void> {
    const signedIn = await isSignedIn(session.host);
    if (own !== session.round) {
        return;
    }
    if (signedIn) {
        session.host.replace(callTableAddress(session.tableId));
        return;
    }
    session.show("unfinished");
    recheck(session);
}

function watch(session: SignInSession, popup: SignInWindow): () => void | Promise<void> {
    return () => {
        if (popup.closed) {
            return popupClosed(session, endRound(session));
        }
        const address = addressOf(popup);
        if (address === tablePath(session.tableId)) {
            popup.close();
            endRound(session);
            session.host.replace(callTableAddress(session.tableId));
        } else if (address === NO_ACCESS_PATH) {
            popup.close();
            endRound(session);
            session.show("no-access");
        }
    };
}

function logIn(session: SignInSession): void {
    endRound(session);
    const popup = session.host.open(signInAddress(session.tableId), WINDOW_NAME, WINDOW_FEATURES);
    if (popup === null) {
        session.show("window-blocked");
        return;
    }
    session.show("signing-in");
    session.openWindow = popup;
    session.cancelTimers.push(session.host.every(watch(session, popup), WATCH_INTERVAL_MILLISECONDS));
}

export function createCallSignIn(
    tableId: string,
    host: CallSignInHost,
    show: (view: CallSignInView) => void,
): CallSignIn {
    const session: SignInSession = {
        tableId,
        host,
        show,
        round: 0,
        recheckRound: 0,
        cancelTimers: [],
        cancelRecheck: () => undefined,
        openWindow: null,
    };
    return {
        logIn: () => {
            logIn(session);
        },
        recheck: () => {
            recheck(session);
        },
        stop: () => {
            endRound(session);
        },
    };
}
