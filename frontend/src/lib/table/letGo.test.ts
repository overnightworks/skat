// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { drawnAt, takeAllAway } from "./anchors.fixtures.ts";

const ACE: Card = { suit: "kreuz", rank: "ace" };
const KING: Card = { suit: "herz", rank: "king" };
const PLACE: Place = { x: 195, y: 700, width: 84, turn: 0 };

describe("the card the own hand let go", () => {
    let hand: typeof import("./letGo.ts");

    beforeEach(async () => {
        vi.resetModules();
        hand = await import("./letGo.ts");
    });

    afterEach(takeAllAway);

    it("has the place of the slot it stood in told once", () => {
        hand.cardLetGo(ACE, drawnAt(PLACE));

        expect(hand.letGoPlaceOf({ ...ACE })).toEqual(PLACE);
        expect(hand.letGoPlaceOf(ACE)).toBeUndefined();
    });

    it("keeps the place it was let go at, wherever its slot is drawn afterwards", () => {
        const slot = drawnAt(PLACE);
        hand.cardLetGo(ACE, slot);

        slot.getBoundingClientRect = () => ({ left: 0, top: 0, width: 0, height: 0 }) as DOMRect;

        expect(hand.letGoPlaceOf(ACE)).toEqual(PLACE);
    });

    it("keeps its place while another card is asked for", () => {
        hand.cardLetGo(ACE, drawnAt(PLACE));

        expect(hand.letGoPlaceOf(KING)).toBeUndefined();
        expect(hand.letGoPlaceOf(ACE)).toEqual(PLACE);
    });

    it("is none before a hand let a card go", () => {
        expect(hand.letGoPlaceOf(ACE)).toBeUndefined();
    });
});
