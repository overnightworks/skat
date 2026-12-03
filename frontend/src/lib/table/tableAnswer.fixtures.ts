import { expect, vi } from "vitest";
import type { Table } from "../../routes/(start)/tables.ts";

// The server answers every request with the table.
export function answerWith(answer: Table): void {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(answer))),
    );
}

// The path and the JSON body of each request the page sent.
export function requests(): { path: string; body: Record<string, unknown> }[] {
    return vi.mocked(fetch).mock.calls.map(([path, init]) => ({
        path: path as string,
        body: JSON.parse((init as { body: string }).body) as Record<string, unknown>,
    }));
}

export async function afterSending(): Promise<void> {
    await vi.waitFor(() => {
        expect(fetch).toHaveBeenCalled();
    });
}
