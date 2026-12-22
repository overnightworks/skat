// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { drawnAt, mark, markBackdrop, takeAllAway } from "./anchors.fixtures.ts";
import { boxAt, clipBackdrops, marks, partAt, placeAt, tileAt, type Anchor } from "./anchors.ts";

const SLOT: Anchor = { role: "trick-slot", seat: 1 };
const PLACE = { x: 200, y: 300, width: 64, turn: 0 };
const SEVEN: Anchor = { role: "held", card: { suit: "karo", rank: "seven" } };
const ACE: Anchor = { role: "held", card: { suit: "karo", rank: "ace" } };

const CHAIR: Anchor = { role: "chair", seat: 2 };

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
        { other: "a back of its seat's hidden cards", anchor: { role: "back", seat: 1, index: 0 } },
        { other: "a card of the skat", anchor: { role: "skat", index: 1 } },
        { other: "the dealer's deck", anchor: { role: "deck" } },
    ])("answers nothing for $other, which no look marked", ({ anchor }) => {
        mark(drawnAt(PLACE), SLOT);

        expect(placeAt(anchor)).toBeUndefined();
        expect(partAt(anchor)).toBeUndefined();
        expect(partAt(SLOT, "card")).toBeUndefined();
    });

    it("answers the plain box of what is marked for it and for each part of it", () => {
        mark(drawnAt(PLACE), SLOT);
        mark(drawnAt({ ...PLACE, width: 20 }), SLOT, "shade");

        expect(boxAt(SLOT)).toEqual({ left: 168, top: 268, width: 64, height: 64 });
        expect(boxAt(SLOT, "shade")).toEqual({ left: 190, top: 290, width: 20, height: 20 });
        expect(boxAt(SLOT, "card")).toBeUndefined();
        expect(boxAt({ role: "deck" })).toBeUndefined();
    });

    it("answers where the dealer's deck lies, of which a table has one", () => {
        const deck = drawnAt(PLACE);
        mark(deck, { role: "deck" });

        expect(placeAt({ role: "deck" })).toEqual(PLACE);
        expect(partAt({ role: "deck" })).toBe(deck);
        expect(partAt(SLOT)).toBeUndefined();
    });

    it("tells one held card from another by its suit and rank", () => {
        const [seven, ace] = [drawnAt(PLACE), drawnAt(PLACE)];
        mark(seven, SEVEN);
        mark(ace, ACE);

        expect(partAt({ role: "held", card: { suit: "karo", rank: "seven" } })).toBe(seven);
        expect(partAt(ACE)).toBe(ace);
    });

    it.each<{ what: string; one: Anchor; other: Anchor }>([
        {
            what: "one back of a chair's hidden cards from the next",
            one: { role: "back", seat: 1, index: 10 },
            other: { role: "back", seat: 1, index: 11 },
        },
        {
            what: "a back of one chair from the same back of another",
            one: { role: "back", seat: 1, index: 10 },
            other: { role: "back", seat: 2, index: 10 },
        },
        {
            what: "one card of the skat from the other",
            one: { role: "skat", index: 0 },
            other: { role: "skat", index: 1 },
        },
    ])("tells $what", ({ one, other }) => {
        const [first, second] = [drawnAt(PLACE), drawnAt(PLACE)];
        mark(first, one);
        mark(second, other);

        expect(partAt({ ...one })).toBe(first);
        expect(partAt(other)).toBe(second);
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

describe("a drawn piece of the fixtures", () => {
    const play = (piece: ReturnType<typeof drawnAt>): Animation => piece.animate([], { duration: 1 });

    it("answers what plays on it alone, and on what is drawn in it when asked with its subtree", () => {
        const [outer, inner] = [drawnAt(PLACE), drawnAt(PLACE)];
        outer.append(inner);
        play(outer);
        play(inner);

        expect(outer.getAnimations()).toHaveLength(1);
        expect(outer.getAnimations({ subtree: false })).toHaveLength(1);
        expect(outer.getAnimations({ subtree: true })).toHaveLength(2);
    });

    it("stops what it plays once, however often it is cancelled", () => {
        const piece = drawnAt(PLACE);
        const played = play(piece);
        play(piece);

        played.cancel();
        played.cancel();

        expect(piece.playing).toHaveLength(1);
    });
});

describe("the tile a call reads at a chair", () => {
    it("answers the box, the shape and the corner radii of the element marked as the chair", () => {
        const tile = drawnAt(PLACE);
        tile.style.setProperty("--call-tile-shape", " rect ");
        tile.style.borderRadius = "4px 6px 8px 10px";
        mark(tile, CHAIR);

        expect(tileAt(2)).toEqual({
            rect: { x: 168, y: 268, width: 64, height: 64 },
            shape: "rect",
            radii: { tl: 4, tr: 6, br: 8, bl: 10 },
        });
    });

    it("answers a radius that is no length in px as not a number, which no call is told", () => {
        const tile = drawnAt(PLACE);
        tile.style.borderRadius = "50%";
        mark(tile, CHAIR);

        expect(Object.values(tileAt(2)?.radii ?? {}).every(Number.isNaN)).toBe(true);
    });

    it("answers nothing for a chair no look marked", () => {
        mark(drawnAt(PLACE), CHAIR);

        expect(tileAt(1)).toBeUndefined();
    });
});

describe("the backdrops a call cuts its windows out of", () => {
    const clipOf = (element: HTMLElement): string => element.style.getPropertyValue("clip-path");

    it("writes each marked backdrop the clip for the box it stands in", () => {
        const [first, second] = [drawnAt(PLACE), drawnAt({ ...PLACE, width: 20 })];
        markBackdrop(first);
        markBackdrop(second);

        clipBackdrops((owner) => `inset(${String(owner.left)}px ${String(owner.width)}px)`);

        expect(clipOf(first)).toBe("inset(168px 64px)");
        expect(clipOf(second)).toBe("inset(190px 20px)");
    });

    it("leaves a backdrop whole when its clip is empty", () => {
        const element = drawnAt(PLACE);
        markBackdrop(element);
        clipBackdrops(() => "inset(1px)");

        clipBackdrops(() => "");

        expect(clipOf(element)).toBe("");
    });

    it("writes a clip only when it differs from the one written last", () => {
        const element = drawnAt(PLACE);
        markBackdrop(element);
        clipBackdrops(() => "inset(1px)");
        element.style.removeProperty("clip-path");

        clipBackdrops(() => "inset(1px)");
        expect(clipOf(element)).toBe("");

        clipBackdrops(() => "inset(2px)");
        expect(clipOf(element)).toBe("inset(2px)");
    });

    it("writes nothing to a backdrop once its element is taken away", () => {
        const element = drawnAt(PLACE);
        markBackdrop(element)();

        clipBackdrops(() => "inset(1px)");

        expect(clipOf(element)).toBe("");
    });
});
