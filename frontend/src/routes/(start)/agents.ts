import type { AgentControlOutcome, AgentControlRefusal } from "overnightworks-design";
import {
    CALL_REFUSAL_TOKENS,
    TABLE_AGENT_CALL_SUFFIX,
    TABLE_AGENT_SEND_AWAY_SUFFIX,
    TABLE_AGENTS_SUFFIX,
    TABLES_PATH,
    type AgentControlAnswer,
    type CallRefusalAnswer,
    type EndedAgentRowAnswer,
} from "#lib/wire.ts";
import { CONFLICT_STATUS, fetchOrNull, fetchSigningInAgain, isRefusal, NOT_FOUND_STATUS } from "./tables.ts";

// The control that calls agents and one of its rows, as the server sends them with the kit's words for an ended row.
type WireRow = AgentControlAnswer["rows"][number];
export type AgentRow =
    Exclude<WireRow, EndedAgentRowAnswer> | (Omit<EndedAgentRowAnswer, "outcome"> & { outcome: AgentControlOutcome });
export type AgentsControl = Omit<AgentControlAnswer, "rows"> & { rows: AgentRow[] };
type AgentsAnswer = { kind: "control"; control: AgentsControl } | { kind: "missing" } | { kind: "failed" };
type CallAnswer = AgentsAnswer | { kind: "refused"; reason: AgentControlRefusal };

// The kit has no words yet for a call that ended, or was refused, because someone at the table has not said yes to
// agents (overnightworks/design#359). Until it has, the row reads busy and the refusal reads agent-unavailable.
function kitOutcome(outcome: EndedAgentRowAnswer["outcome"]): AgentControlOutcome {
    return outcome === "not-everyone-agreed" ? "busy" : outcome;
}

function kitRefusal(reason: CallRefusalAnswer["reason"]): AgentControlRefusal {
    return reason === "not-everyone-agreed" ? "agent-unavailable" : reason;
}

function kitControl(control: AgentControlAnswer): AgentsControl {
    return {
        ...control,
        rows: control.rows.map((row) => (row.state === "ended" ? { ...row, outcome: kitOutcome(row.outcome) } : row)),
    };
}

// The next read of an `inviting` row is at least this long after the last, so a clock that runs ahead asks once more
// and never in a tight loop; a read that failed is asked again after the retry wait while a row is `inviting`.
const MINIMUM_REREAD_SECONDS = 1;
// The agent's accept ends a call at once when no chair is free or the owner is away, and nothing wakes the page for
// that, so an `inviting` row is read again at least this often.
const INVITING_REREAD_SECONDS = 3;
const FAILED_REREAD_MILLISECONDS = 5000;

function agentsPath(id: string): string {
    return `${TABLES_PATH}/${encodeURIComponent(id)}${TABLE_AGENTS_SUFFIX}`;
}

async function answerOfAgents(answer: Response | null): Promise<AgentsAnswer> {
    if (answer === null) return { kind: "failed" };
    if (answer.status === NOT_FOUND_STATUS) return { kind: "missing" };
    if (!answer.ok) return { kind: "failed" };
    try {
        return { kind: "control", control: kitControl((await answer.json()) as AgentControlAnswer) };
    } catch {
        // A body that could not be read or decoded is a failed answer, so the follower asks again.
        return { kind: "failed" };
    }
}

// A read never signs in again, a refused one is a failed answer: the page's stream owns that sign-in, and a read that
// races it would reload into the sign-in page instead of going through the issuer.
export async function readAgents(id: string): Promise<AgentsAnswer> {
    return answerOfAgents(await fetchOrNull(agentsPath(id)));
}

async function actOnAgent(id: string, key: string, suffix: string, init: RequestInit): Promise<CallAnswer> {
    const answer = await fetchSigningInAgain(`${agentsPath(id)}/${encodeURIComponent(key)}${suffix}`, init);
    if (answer?.status !== CONFLICT_STATUS) return answerOfAgents(answer);
    try {
        const body: unknown = await answer.json();
        return isRefusal<CallRefusalAnswer>(body, CALL_REFUSAL_TOKENS)
            ? { kind: "refused", reason: kitRefusal(body.reason) }
            : { kind: "failed" };
    } catch {
        return { kind: "failed" };
    }
}

// The tap is the call: no command id, because the same call again changes nothing twice.
export function callAgent(id: string, key: string): Promise<CallAnswer> {
    return actOnAgent(id, key, TABLE_AGENT_CALL_SUFFIX, { method: "POST" });
}

// The command id is the retry key of the send-away: each tap brings its own, and nothing is retried.
export function sendAgentAway(id: string, key: string, commandId: string): Promise<CallAnswer> {
    return actOnAgent(id, key, TABLE_AGENT_SEND_AWAY_SUFFIX, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ command_id: commandId }),
    });
}

// Seconds until the next read while a row is `inviting`: the nearest invitation's end on the server, never less than
// one and never more than the wait for an accept; null with no such row.
export function rereadAfterSeconds(control: AgentsControl): number | null {
    const waits = control.rows.flatMap((row) => (row.state === "inviting" ? [row.ends_in_seconds] : []));
    return waits.length === 0 ? null : Math.max(MINIMUM_REREAD_SECONDS, Math.min(INVITING_REREAD_SECONDS, ...waits));
}

function rereadMillisecondsOf(control: AgentsControl): number | null {
    const seconds = rereadAfterSeconds(control);
    return seconds === null ? null : seconds * 1000;
}

// The one pending read of the control: it is due while a row is `inviting`, and a new schedule replaces it.
function createRereadTimer(reread: () => void): {
    schedule: (milliseconds: number | null) => void;
    inviting: () => boolean;
    cancel: () => void;
} {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let inviting = false;
    return {
        schedule: (milliseconds) => {
            clearTimeout(timer);
            inviting = milliseconds !== null;
            if (milliseconds !== null) timer = setTimeout(reread, milliseconds);
        },
        inviting: () => inviting,
        cancel: () => {
            clearTimeout(timer);
        },
    };
}

export type AgentsFollower = {
    read: () => Promise<void>;
    call: (key: string) => Promise<void>;
    sendAway: (key: string) => Promise<void>;
    stop: () => void;
};

// One request at a time, its answer shown before the next request goes out: the server answers in the order the page
// asked, so an older answer never replaces a newer one or restarts the timer of a row that has ended.
function createInOrder(): <T>(request: () => Promise<T>) => Promise<T> {
    let requests: Promise<unknown> = Promise.resolve();
    return (request) => {
        const answered = requests.then(request);
        requests = answered.catch(() => undefined);
        return answered;
    };
}

// Reads the control and follows it, and says when a read failed so the rows of an earlier read are not offered:
// while a row is `inviting`, it reads again soon, until no row is. The server's clock decides when an invitation
// ends and how; the page's clock only times the next read.
export function followAgents(
    id: string,
    onControl: (control: AgentsControl) => void,
    onRefusal: (reason: AgentControlRefusal | null) => void,
    onFailed: () => void,
): AgentsFollower {
    let stopped = false;
    const rereads = createRereadTimer(() => void read());
    const inOrder = createInOrder();

    function show(answer: AgentsAnswer): void {
        if (answer.kind === "control") {
            onControl(answer.control);
            rereads.schedule(rereadMillisecondsOf(answer.control));
        } else if (answer.kind === "failed") {
            onFailed();
            if (rereads.inviting()) rereads.schedule(FAILED_REREAD_MILLISECONDS);
        }
    }

    function read(): Promise<void> {
        return inOrder(async () => {
            const answer = await readAgents(id);
            if (!stopped) show(answer);
        });
    }

    // A tap on a row: the refusal is cleared, the request goes in its turn, and a refused one is followed by a read.
    async function act(request: () => Promise<CallAnswer>): Promise<void> {
        onRefusal(null);
        const refused = await inOrder(async () => {
            const answer = await request();
            if (stopped) return false;
            if (answer.kind === "control" || answer.kind === "missing") {
                show(answer);
                return false;
            }
            onRefusal(answer.kind === "refused" ? answer.reason : "try-again");
            return true;
        });
        if (refused) await read();
    }

    return {
        read,
        call: (key) => act(() => callAgent(id, key)),
        sendAway: (key) => act(() => sendAgentAway(id, key, crypto.randomUUID())),
        stop: () => {
            stopped = true;
            rereads.cancel();
        },
    };
}
