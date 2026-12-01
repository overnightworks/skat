// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { letGoPlaceOf } from "#lib/takt/letGo.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { cardDrag, type CardActions, type Press } from "./cardDrag.svelte.ts";

const CARD: Card = { suit: "herz", rank: "ace" };
const CARD_HEIGHT = 100;
const FAR_ABOVE = -80;
const A_LITTLE_ABOVE = -20;

type Pointer = { y?: number; primary?: boolean; button?: number; kind?: string };

describe("the drag of a card", () => {
    let slot: HTMLElement;
    let button: HTMLButtonElement;
    let held = $state<Card[]>([]);
    let actions: CardActions & { plays: Card[]; taps: Card[] };
    let cleanup: () => void;
    let drag: ReturnType<typeof cardDrag>;

    function pointer({ y = 0, primary = true, button: which = 0, kind = "mouse" }: Pointer): Press {
        return {
            button: which,
            isPrimary: primary,
            pointerId: 1,
            pointerType: kind,
            clientX: 0,
            clientY: y,
            currentTarget: button,
        } as unknown as Press;
    }

    function drive(refused = false): void {
        actions = {
            plays: [],
            taps: [],
            tap(card) {
                this.taps.push(card);
            },
            play(card) {
                this.plays.push(card);
                return Promise.resolve(!refused);
            },
        };
    }

    beforeEach(() => {
        slot = document.createElement("div");
        button = document.createElement("button");
        slot.append(button);
        button.setPointerCapture = vi.fn();
        Object.defineProperty(button, "offsetHeight", { value: CARD_HEIGHT });
        held = [CARD];
        drive();
        cleanup = $effect.root(() => {
            drag = cardDrag(() => held);
        });
    });

    afterEach(() => {
        cleanup();
    });

    it("plays a card moved upward past the threshold and keeps it raised until it leaves the hand", async () => {
        drag.press(pointer({}), CARD);
        drag.move(pointer({ y: FAR_ABOVE }));
        expect(slot.style.getPropertyValue("--drag-y")).toBe(`${String(FAR_ABOVE)}px`);
        expect(drag.isRaised(CARD)).toBe(true);

        await drag.release(pointer({ y: FAR_ABOVE }), actions);

        expect(actions.plays).toEqual([CARD]);
        expect(drag.isRaised(CARD)).toBe(true);
        held = [];
        flushSync();
        expect(drag.isRaised(CARD)).toBe(false);
    });

    it("puts a card back after a short move and plays nothing", async () => {
        drag.press(pointer({}), CARD);
        drag.move(pointer({ y: A_LITTLE_ABOVE }));

        await drag.release(pointer({ y: A_LITTLE_ABOVE }), actions);

        expect(actions.plays).toEqual([]);
        expect(slot.style.getPropertyValue("--drag-y")).toBe("");
        expect(drag.isRaised(CARD)).toBe(false);
    });

    it("puts a card back after a refused play", async () => {
        drive(true);
        drag.press(pointer({}), CARD);
        drag.move(pointer({ y: FAR_ABOVE }));

        await drag.release(pointer({ y: FAR_ABOVE }), actions);

        expect(slot.style.getPropertyValue("--drag-y")).toBe("");
        expect(drag.isRaised(CARD)).toBe(false);
    });

    it("puts a card back when the pointer is cancelled", () => {
        drag.press(pointer({}), CARD);
        drag.move(pointer({ y: FAR_ABOVE }));

        drag.cancel(pointer({ y: FAR_ABOVE }));

        expect(slot.style.getPropertyValue("--drag-y")).toBe("");
        expect(drag.isRaised(CARD)).toBe(false);
    });

    it.each([
        ["a second finger", { primary: false }],
        ["the secondary button", { button: 2 }],
    ])("does not take hold of a card for %s", (_name, press) => {
        drag.press(pointer({ ...press }), CARD);

        expect(drag.isRaised(CARD)).toBe(false);
    });

    it("ignores the move, the release and the cancel of a pointer that is not the primary one", async () => {
        drag.press(pointer({}), CARD);

        drag.move(pointer({ y: FAR_ABOVE, primary: false }));
        await drag.release(pointer({ y: FAR_ABOVE, primary: false }), actions);
        drag.cancel(pointer({ y: FAR_ABOVE, primary: false }));

        expect(slot.style.getPropertyValue("--drag-y")).toBe("");
        expect(actions.plays).toEqual([]);
        expect(drag.isRaised(CARD)).toBe(true);
    });

    it("lets a click after a mouse drag tap nothing, and the next click tap", async () => {
        drag.press(pointer({}), CARD);
        await drag.release(pointer({ y: A_LITTLE_ABOVE }), actions);

        drag.tapUnlessDragged({ currentTarget: button }, actions, CARD);
        expect(actions.taps).toEqual([]);

        drag.tapUnlessDragged({ currentTarget: button }, actions, CARD);
        expect(actions.taps).toEqual([CARD]);
        expect(letGoPlaceOf(CARD)).toBeDefined();
    });

    it("taps through a touch drag's own click", async () => {
        drag.press(pointer({ kind: "touch" }), CARD);
        await drag.release(pointer({ y: A_LITTLE_ABOVE, kind: "touch" }), actions);

        drag.tapUnlessDragged({ currentTarget: button }, actions, CARD);

        expect(actions.taps).toEqual([CARD]);
    });
});
