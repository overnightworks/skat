import { vi } from "vitest";

/** The browser's `EventSource` as a test drives it: it opens nothing and says what the test makes it say. */
export class FakeEventSource {
    static opened: FakeEventSource[] = [];
    static openedAt: number[] = [];
    onerror: (() => void) | null = null;
    readonly listeners = new Map<string, (event: MessageEvent<string>) => void>();
    close = vi.fn();
    constructor(readonly url: string) {
        FakeEventSource.opened.push(this);
        FakeEventSource.openedAt.push(Date.now());
    }
    addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
        this.listeners.set(type, listener);
    }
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
