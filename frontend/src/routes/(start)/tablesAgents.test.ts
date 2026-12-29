import { describe, expect, it } from "vitest";
import { chairWith, tableWith } from "#lib/table.fixtures.ts";
import { seatedAgentsKey, type Chair, type Table } from "./tables.ts";

describe("the key of the agents that sit", () => {
    const chairOf = (seat: number, occupant_name: string | null, occupant_kind: Chair["occupant_kind"]): Chair =>
        chairWith(seat, { occupant_name, occupant_kind });
    const tableOf = (...chairs: Chair[]): Table => tableWith({ chairs });

    it("differs when two agents of one name swap one chair in a wake that skipped versions", () => {
        const before = { ...tableOf(chairOf(1, "Felix", "person"), chairOf(2, "Nova", "agent")), version: 4 };
        const after = { ...before, version: 6 };

        expect(seatedAgentsKey(before, after)).not.toBe(seatedAgentsKey(undefined, before));
    });

    it("differs when a plain-named agent replaces an agent whose name ends in the skipped version", () => {
        const before = { ...tableOf(chairOf(2, "Nova@6", "agent")), version: 4 };
        const after = { ...tableOf(chairOf(2, "Nova", "agent")), version: 6 };

        expect(seatedAgentsKey(before, after)).not.toBe(seatedAgentsKey(undefined, before));
    });

    it("stays the same for the next version while the same agents sit", () => {
        const before = { ...tableOf(chairOf(2, "Nova", "agent")), version: 4 };

        expect(seatedAgentsKey(before, { ...before, version: 5 })).toBe(seatedAgentsKey(undefined, before));
    });
});
