import { vi } from "vitest";
import { FakeEventSource } from "./fakeEventSource.ts";

/** One thing the page meets: a stream event it receives, or a command it sends and the answer it gets. */
export type Step =
    | { kind: "stream"; event: string; data: string }
    | {
          kind: "exchange";
          method: string;
          path: string;
          body: Record<string, unknown>;
          status: number;
          answer: unknown;
      };

/** What the backend said to one viewer of a table: the answers its page reads on opening, then the stages it lives through. */
export type Transcript = {
    scenario: string;
    role: string;
    table: string;
    people: Record<string, string>;
    reads: Record<string, { status: number; body: unknown }>;
    stages: Step[][];
};

const MAXIMUM_TASKS_WAITED = 2000;
// The backend answers under this prefix; the page's own files (its sounds) come from the dev server as in any run.
const API_PREFIX = "/api/";

export type Request = { method: string; path: string; body: unknown };

// A macrotask the test's fake timers leave alone.
function nextTask(): Promise<void> {
    return new Promise((done) => {
        const channel = new MessageChannel();
        channel.port1.onmessage = () => {
            done();
        };
        channel.port2.postMessage(0);
    });
}

/**
 * The server of one viewer's transcript, standing where the page reaches it: `fetch` and `EventSource`. It holds no
 * payload and no rule of its own. Each stage starts with `advance`: its stream events reach the page in order, a command
 * waits for the page to send it, and the events after it follow its answer. A request the transcript does not hold is
 * answered with a network failure and named in `unexpected`.
 */
export class WirePlayer {
    readonly requests: Request[] = [];
    readonly unexpected: string[] = [];
    private stage = -1;
    private pending: Step[] = [];

    constructor(private readonly transcript: Transcript) {
        FakeEventSource.opened = [];
        const flush = () => this.flush();
        // The page adds its listeners right after it opens a source, so the first events wait one microtask.
        vi.stubGlobal(
            "EventSource",
            class extends FakeEventSource {
                constructor(url: string) {
                    super(url);
                    queueMicrotask(() => void flush());
                }
            },
        );
        const assets = globalThis.fetch.bind(globalThis);
        vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
            pathOf(input).startsWith(API_PREFIX) ? this.serve(input, init) : assets(input, init),
        );
    }

    /** Starts the next stage of the transcript. */
    async advance(): Promise<void> {
        if (this.pending.length > 0)
            throw new Error(`stage ${String(this.stage)} still waits for ${this.pending[0]?.kind ?? ""}`);
        this.stage += 1;
        this.pending = [...(this.transcript.stages[this.stage] ?? [])];
        await this.flush();
        // A source the page has yet to open takes its events when it opens; the stage is told once they are in.
        for (let waited = 0; this.pending[0]?.kind === "stream"; waited += 1) {
            if (waited === MAXIMUM_TASKS_WAITED) throw new Error("the page opened no stream for the stage's events");
            await nextTask();
        }
    }

    private async flush(): Promise<void> {
        const source = FakeEventSource.opened.at(-1);
        for (let step = this.pending[0]; step?.kind === "stream" && source !== undefined; step = this.pending[0]) {
            this.pending.shift();
            await nextTask();
            source.send(step.event, step.data);
        }
    }

    private serve(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
        const path = pathOf(input);
        const method = init?.method ?? "GET";
        const body = typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : null;
        this.requests.push({ method, path, body });
        const read = method === "GET" ? this.transcript.reads[path] : undefined;
        if (read !== undefined) return Promise.resolve(Response.json(read.body, { status: read.status }));
        const step = this.pending[0];
        if (step?.kind === "exchange" && step.method === method && step.path === path && sameCommand(step.body, body)) {
            this.pending.shift();
            void nextTask().then(() => this.flush());
            return Promise.resolve(Response.json(step.answer, { status: step.status }));
        }
        this.unexpected.push(`${method} ${path} ${JSON.stringify(body)}`);
        return Promise.reject(new TypeError("no such request in the transcript"));
    }
}

function pathOf(input: RequestInfo | URL): string {
    const address = input instanceof Request ? input.url : input;
    return new URL(address, location.href).pathname;
}

// A command's own id is the page's to choose; every other field is the transcript's.
function sameCommand(recorded: Record<string, unknown>, sent: Record<string, unknown> | null): boolean {
    if (sent === null) return false;
    const fields = { ...sent };
    delete fields.command_id;
    return JSON.stringify(Object.entries(fields).sort()) === JSON.stringify(Object.entries(recorded).sort());
}
