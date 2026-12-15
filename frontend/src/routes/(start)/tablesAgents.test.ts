import { describe, expect, it } from "vitest";
import { BARE_TABLE_FIELDS, TABLE_ID } from "#lib/table.fixtures.ts";
import { seatedAgentsKey, streamedAgentFactsAfter, type Chair, type Table } from "./tables.ts";

describe("the key of the agents that sit", () => {
    const chairOf = (seat: number, occupant_name: string | null, occupant_kind: Chair["occupant_kind"]): Chair => ({
        seat,
        occupant_name,
        occupant_kind,
        is_mine: false,
        is_away: false,
        ready: false,
        total: null,
        hand: null,
        former_holder_name: null,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
    });
    const tableOf = (...chairs: Chair[]): Table => ({
        id: TABLE_ID,
        version: 1,
        chairs,
        watchers: 0,
        reactions: [],
        hand: null,
        ...BARE_TABLE_FIELDS,
    });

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

describe("streamedAgentFactsAfter", () => {
    const live = { ...BARE_TABLE_FIELDS, id: TABLE_ID, version: 7, chairs: [], watchers: 2, reactions: [], hand: null };
    const ended = {
        ...live,
        version: 8,
        watchers: 0,
        ended: {
            reason: "closed",
            empty_seconds: null,
            unplayed_days: null,
            closed_by_name: null,
            standings: null,
            game_count: null,
        },
    } satisfies Table;
    const none = { version: null, watchers: 0, seated: "" };

    it("follows the version and the watchers of a live table", () => {
        expect(streamedAgentFactsAfter(none, undefined, live)).toMatchObject({ version: 7, watchers: 2 });
    });

    it("keeps the facts before an ended table, which has no agents to read", () => {
        const facts = streamedAgentFactsAfter(none, undefined, live);

        expect(streamedAgentFactsAfter(facts, live, ended)).toBe(facts);
    });
});
