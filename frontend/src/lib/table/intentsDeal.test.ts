import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Cue } from "#lib/cues.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { stubBrowser } from "../../testing/stubBrowser.ts";

const DEALT: Cue = { kind: "dealt" };
const TABLE_BETWEEN_HANDS = { hand: null } as unknown as Table;
const tapped = { type: "pointerdown" } as PointerEvent;
const pressed = (key: string): KeyboardEvent => ({ type: "keydown", key }) as KeyboardEvent;

// The stage is module state, so each test deals on a stage of its own, on a page whose player lets it move.
async function dealingPage() {
    vi.resetModules();
    stubBrowser({ reducedMotion: true, stored: JSON.stringify({ replayMotion: true }) });
    const { loadSettings } = await import("#lib/settings.svelte.ts");
    loadSettings();
    const stage = await import("#lib/stage.svelte.ts");
    const { endDeal } = await import("./intents.ts");
    stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
    return { stage, endDeal };
}

describe("the deal a tap or a key press ends", () => {
    beforeEach(() => {
        vi.useFakeTimers();
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.unstubAllGlobals();
    });

    it.each([
        { by: "a tap anywhere on the page", event: tapped },
        { by: "a letter", event: pressed("a") },
        { by: "the tabulator", event: pressed("Tab") },
        { by: "the space bar", event: pressed(" ") },
    ])("is over at once for $by", async ({ event }) => {
        const { stage, endDeal } = await dealingPage();
        expect(stage.dealHoldsTheKeys()).toBe(true);

        endDeal(event);

        expect(stage.dealHoldsTheKeys()).toBe(false);
    });

    it.each(["Shift", "Control", "Alt", "AltGraph", "Meta"])("goes on for %s pressed alone", async (key) => {
        const { stage, endDeal } = await dealingPage();

        endDeal(pressed(key));

        expect(stage.dealHoldsTheKeys()).toBe(true);
    });

    it("changes nothing while none deals", async () => {
        const { stage, endDeal } = await dealingPage();
        endDeal(tapped);

        endDeal(tapped);

        expect(stage.isDealing()).toBe(false);
    });
});
