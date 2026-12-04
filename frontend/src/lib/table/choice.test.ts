import { describe, expect, it } from "vitest";
import { table } from "#lib/cues.fixtures.ts";
import type { Chair, Table } from "../../routes/(start)/tables.ts";
import { freeChairAt, sitStep } from "./choice.ts";

const OPEN = 2;

function withChair(source: Table, seat: number, changes: Partial<Chair>): Table {
    return {
        ...source,
        chairs: source.chairs.map((chair) => (chair.seat === seat ? { ...chair, ...changes } : chair)),
    };
}

// Seat 1 is the viewer's own unless she `watching`, seat 2 is free, and seat 3 may be hers to return to.
function tableWith(options: {
    watching?: boolean;
    handWaits?: boolean;
    between?: boolean;
    returning?: boolean;
}): Table {
    const dealt = table(1, [10, 10, 10]);
    let seen = withChair(dealt, OPEN, { occupant_name: null });
    if (options.watching !== true) seen = withChair(seen, 1, { is_mine: true });
    if (options.returning === true) seen = withChair(seen, 3, { occupant_name: null, is_mine_to_return: true });
    const hand = options.between === true ? null : { ...(dealt.hand as NonNullable<Table["hand"]>) };
    if (hand !== null && options.handWaits === true) hand.waiting_seat = OPEN;
    return { ...seen, hand };
}

describe("a free chair as the viewer meets it", () => {
    it.each([
        { case: "a watcher may take it", options: { watching: true }, seat: OPEN, free: "take" },
        { case: "a sitter may invite to it", options: {}, seat: OPEN, free: "invite" },
        { case: "an occupied chair is no free chair", options: { watching: true }, seat: 1, free: null },
        {
            case: "the chair she left is hers to return to",
            options: { watching: true, returning: true },
            seat: 3,
            free: "return",
        },
        {
            case: "every other free chair is locked to her",
            options: { watching: true, returning: true },
            seat: OPEN,
            free: "locked",
        },
    ])("$case", ({ options, seat, free }) => {
        expect(freeChairAt(tableWith(options), seat)).toBe(free);
    });

    it("is none for a seat the table does not have", () => {
        expect(freeChairAt(tableWith({ watching: true }), 9)).toBeNull();
    });
});

describe("a tap on a free chair", () => {
    it.each([
        { case: "sits at once between hands", options: { watching: true, between: true }, seat: OPEN, step: "sit" },
        { case: "sits at once while the hand has no open chair", options: { watching: true }, seat: OPEN, step: "sit" },
        { case: "asks first while a hand runs", options: { watching: true, handWaits: true }, seat: OPEN, step: "ask" },
        {
            case: "does not ask a person returning to her own chair",
            options: { watching: true, handWaits: true, returning: true },
            seat: 3,
            step: "sit",
        },
    ])("$case", ({ options, seat, step }) => {
        expect(sitStep(tableWith(options), seat)).toBe(step);
    });
});
