import { vi } from "vitest";
import type { Table } from "../../routes/(start)/tables.ts";

// The server answers every request with the table.
export function answerWith(answer: Table): void {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() => Promise.resolve(Response.json(answer))),
    );
}
