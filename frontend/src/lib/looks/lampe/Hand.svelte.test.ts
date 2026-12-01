// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Card, HandCard, HandScene } from "#lib/table/scene.ts";
import Hand from "./Hand.svelte";

const PLAYABLE: Card = { suit: "herz", rank: "ace" };
const BLOCKED: Card = { suit: "pik", rank: "seven" };
const FAR_ABOVE = -200;

const NAMES = new Map([
    [PLAYABLE, "Herz Ass"],
    [BLOCKED, "Pik Sieben"],
]);
const cardName = (card: Card): string => NAMES.get(card) ?? "";

const entry = (card: Card, changes: Partial<HandCard> = {}): HandCard => ({
    card,
    name: cardName(card),
    trump: false,
    playable: true,
    lifted: false,
    ...changes,
});

describe("the hand the lampe look draws from the scene", () => {
    let mounted: ReturnType<typeof mount> | undefined;
    const intents = { lift: vi.fn(), play: vi.fn() };

    afterEach(async () => {
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
        intents.lift.mockReset();
        intents.play.mockReset();
    });

    function show(cards: HandCard[], follow: string | null = null, busy = false): void {
        const hand: HandScene = { name: "Deine Karten", cards };
        mounted = mount(Hand, { target: document.body, props: { hand, follow, busy, intents } });
        flushSync();
    }

    function pointer(type: string, clientY: number): Event {
        return Object.assign(new Event(type, { bubbles: true }), {
            button: 0,
            isPrimary: true,
            pointerId: 1,
            pointerType: "touch",
            clientX: 0,
            clientY,
        });
    }

    function keyOf(card: Card): HTMLButtonElement {
        const key = document.querySelector<HTMLButtonElement>(`button[aria-label="${cardName(card)}"]`);
        expect(key).not.toBeNull();
        const found = key as HTMLButtonElement;
        found.setPointerCapture = () => undefined;
        return found;
    }

    it("makes a playable card a key and a card that may not go only a named picture", () => {
        show([entry(PLAYABLE), entry(BLOCKED, { playable: false })]);

        expect([
            document.querySelector("ul")?.getAttribute("aria-label"),
            document.querySelectorAll("button")[0]?.getAttribute("aria-label"),
            document.querySelectorAll("button"),
            document.querySelector('[role="img"]')?.getAttribute("aria-label"),
        ]).toEqual(["Deine Karten", cardName(PLAYABLE), expect.objectContaining({ length: 1 }), cardName(BLOCKED)]);
    });

    it("marks the lifted card with the swipe hint and a trump with its edge", () => {
        show([entry(PLAYABLE, { lifted: true, trump: true }), entry(BLOCKED)]);

        expect([
            keyOf(PLAYABLE).getAttribute("aria-pressed"),
            document.querySelectorAll(".swipe"),
            document.querySelector<HTMLElement>(".held")?.dataset.trump,
        ]).toEqual(["true", expect.objectContaining({ length: 1 }), "true"]);
    });

    it("says what to follow only when the scene has a line for it", () => {
        show([entry(PLAYABLE)], "Herz bedienen");

        expect(document.querySelector(".follow")?.textContent).toBe("Herz bedienen");
    });

    it("lifts a card on a tap", () => {
        show([entry(PLAYABLE)]);

        keyOf(PLAYABLE).click();

        expect(intents.lift).toHaveBeenCalledWith(PLAYABLE);
    });

    it("plays a card dropped far above where it was pressed", async () => {
        intents.play.mockResolvedValue(true);
        show([entry(PLAYABLE)]);

        keyOf(PLAYABLE).dispatchEvent(pointer("pointerdown", 0));
        keyOf(PLAYABLE).dispatchEvent(pointer("pointermove", FAR_ABOVE));
        keyOf(PLAYABLE).dispatchEvent(pointer("pointerup", FAR_ABOVE));
        await Promise.resolve();
        flushSync();

        expect(intents.play).toHaveBeenCalledWith(PLAYABLE);
        expect(document.querySelectorAll(".dragging")).toHaveLength(1);
    });

    it("does not play a card whose pointer was cancelled", () => {
        show([entry(PLAYABLE)]);

        keyOf(PLAYABLE).dispatchEvent(pointer("pointerdown", 0));
        keyOf(PLAYABLE).dispatchEvent(pointer("pointercancel", FAR_ABOVE));

        expect(intents.play).not.toHaveBeenCalled();
    });

    it("lets no card be played while a card is under way", () => {
        show([entry(PLAYABLE)], null, true);

        expect(keyOf(PLAYABLE).disabled).toBe(true);
    });
});
