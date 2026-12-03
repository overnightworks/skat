// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { drawnAt, mark, takeAllAway } from "./anchors.fixtures.ts";
import { marks, partAt, placeAt, type Anchor } from "./anchors.ts";

const SLOT: Anchor = { role: "trick-slot", seat: 1 };
const PLACE = { x: 200, y: 300, width: 64, turn: 0 };
const SEVEN: Anchor = { role: "held", card: { suit: "karo", rank: "seven" } };
const ACE: Anchor = { role: "held", card: { suit: "karo", rank: "ace" } };

afterEach(takeAllAway);

describe("a place a look marks", () => {
    it("answers where its element is drawn", () => {
        mark(drawnAt(PLACE), SLOT);

        expect(placeAt(SLOT)).toEqual(PLACE);
    });

    it("answers what is marked for it and for each part of it", () => {
        const [rests, shade] = [drawnAt(PLACE), drawnAt(PLACE)];
        mark(rests, SLOT);
        mark(shade, SLOT, "shade");

        expect(partAt(SLOT)).toBe(rests);
        expect(partAt(SLOT, "shade")).toBe(shade);
    });

    it.each<{ other: string; anchor: Anchor }>([
        { other: "another seat", anchor: { role: "trick-slot", seat: 2 } },
        { other: "another role of its seat", anchor: { role: "pile", seat: 1 } },
        { other: "a card held face up", anchor: SEVEN },
    ])("answers nothing for $other, which no look marked", ({ anchor }) => {
        mark(drawnAt(PLACE), SLOT);

        expect(placeAt(anchor)).toBeUndefined();
        expect(partAt(anchor)).toBeUndefined();
        expect(partAt(SLOT, "card")).toBeUndefined();
    });

    it("tells one held card from another by its suit and rank", () => {
        const [seven, ace] = [drawnAt(PLACE), drawnAt(PLACE)];
        mark(seven, SEVEN);
        mark(ace, ACE);

        expect(partAt({ role: "held", card: { suit: "karo", rank: "seven" } })).toBe(seven);
        expect(partAt(ACE)).toBe(ace);
    });

    it("is forgotten once its element is taken away", () => {
        const unmark = mark(drawnAt(PLACE), SLOT);

        unmark();

        expect(placeAt(SLOT)).toBeUndefined();
        expect(partAt(SLOT)).toBeUndefined();
    });

    it("stays with the element that took it over when the one before is taken away afterwards", () => {
        const unmarkFirst = mark(drawnAt(PLACE), SLOT);
        const second = drawnAt(PLACE);
        mark(second, SLOT);

        unmarkFirst();

        expect(partAt(SLOT)).toBe(second);
    });

    it("is marked by one attachment for an equal anchor and part, and by another for any other", () => {
        expect(marks({ role: "trick-slot", seat: 1 }, "card")).toBe(marks({ role: "trick-slot", seat: 1 }, "card"));
        expect(marks(SLOT, "card")).not.toBe(marks(SLOT, "rear"));
        expect(marks(SLOT)).not.toBe(marks({ role: "trick-slot", seat: 2 }));
    });
});
