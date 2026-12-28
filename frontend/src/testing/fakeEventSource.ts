import { vi } from "vitest";

/** Stands in for the browser's `EventSource`: it keeps every stream opened, and a test speaks as the server. */
export class FakeEventSource {
    static readonly opened: FakeEventSource[] = [];
    static readonly openedAt: number[] = [];

    static reset(): void {
        FakeEventSource.opened.length = 0;
        FakeEventSource.openedAt.length = 0;
    }

    static latest(): FakeEventSource {
        const source = FakeEventSource.opened.at(-1);
        if (source === undefined) throw new Error("no stream was opened");
        return source;
    }

    onerror: (() => void) | null = null;
    private readonly listeners = new Map<string, (event: MessageEvent<string>) => void>();
    close = vi.fn();

    constructor(readonly url: string) {
        FakeEventSource.opened.push(this);
        FakeEventSource.openedAt.push(Date.now());
    }

    addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
        this.listeners.set(type, listener);
    }

    // The type "message" is what the browser hands to the stream's unnamed listener.
    send(type: string, data: string) {
        this.listeners.get(type)?.({ data } as MessageEvent<string>);
    }

    // The connection's own event of that name, which the browser fires with no data.
    connect(type: string) {
        this.listeners.get(type)?.(new Event(type) as MessageEvent<string>);
    }

    fail() {
        this.onerror?.();
    }
}
