// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { bidBar, type BidBar } from "#lib/bidBar.ts";
import { EVERY_HAND_DEALT, MIDDLEHAND, table as dealtTable } from "#lib/cues.fixtures.ts";
import BidScale from "#lib/looks/lampe/BidScale.svelte";
import { auctionWith } from "#lib/table.fixtures.ts";
import { BidChoice } from "#lib/table/scene.ts";
import { words } from "#lib/words.ts";

function seatedBar(): BidBar {
    const dealt = dealtTable(1, EVERY_HAND_DEALT, { declaring: null });
    const hand = { ...dealt.hand, auction: auctionWith({ turn_seat: MIDDLEHAND, awaiting: "bid" }) };
    return bidBar({
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === MIDDLEHAND })),
        hand: hand as typeof dealt.hand,
    }) as BidBar;
}

describe("the bid scale", () => {
    let stopped: () => void;
    let mounted: ReturnType<typeof mount>;
    let bar: BidBar;

    beforeEach(() => {
        vi.useFakeTimers();
        let bid!: BidChoice;
        stopped = $effect.root(() => {
            bid = new BidChoice(
                () => ({ bar: null, passed: null, version: 1, strip: null, standingMark: null }),
                () => ({ step: () => Promise.resolve(true), plan: () => Promise.resolve(null) }),
            );
        });
        bar = seatedBar();
        mounted = mount(BidScale, { target: document.body, props: { bar, bid, pick: null, standingMark: null } });
        flushSync();
    });

    afterEach(() => {
        stopped();
        document.body.replaceChildren();
        vi.useRealTimers();
    });

    function nextFrame(): void {
        vi.advanceTimersToNextFrame();
        flushSync();
    }

    const values = (): string[] => [...document.querySelectorAll(".v b")].map((value) => value.textContent);

    it("stands named at once without values and draws every value after the second frame", async () => {
        expect(document.querySelector("[role=group]")?.getAttribute("aria-label")).toBe(words["bid.allValues"]);
        expect(values()).toEqual([]);

        nextFrame();
        expect(values()).toEqual([]);

        nextFrame();
        expect(values()).toEqual(bar.scale.map((each) => String(each.value)));

        await unmount(mounted);
    });

    it.each([
        { name: "before the first frame", frames: 0 },
        { name: "between the two frames", frames: 1 },
    ])("leaves no frame waiting when it is removed $name", async ({ frames }) => {
        for (let frame = 0; frame < frames; frame += 1) nextFrame();

        await unmount(mounted);

        expect(vi.getTimerCount()).toBe(0);
    });
});
