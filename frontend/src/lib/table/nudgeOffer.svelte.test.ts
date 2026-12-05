// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ASK_AGAIN_AFTER } from "#lib/wire.ts";
import type { Nudge } from "../../routes/(start)/nudge.ts";
import { nudgeOffer, type NudgeSight } from "./nudgeOffer.svelte.ts";

const MILLISECONDS_PER_SECOND = 1000;
const AWAITED = 2;
const OTHER = 0;
const mayNudge = (nudges = 0): Nudge => ({ nudges, may_nudge: true, by_name: null });
const at = (version: number, awaited: Nudge | null, other: Nudge | null = null): NudgeSight => ({
    version,
    chairs: [
        { seat: OTHER, nudge: other },
        { seat: AWAITED, nudge: awaited },
    ],
});

describe("the bell a page offers at a chair", () => {
    let stop: (() => void) | undefined;

    beforeEach(() => {
        vi.useFakeTimers();
    });

    afterEach(() => {
        stop?.();
        vi.useRealTimers();
    });

    // A page that sees `first` and whatever it is shown after, with the answer whether it offers the bell at a seat.
    function page(first: NudgeSight | null): {
        offered: (seat?: number) => boolean;
        sees: (next: NudgeSight | null) => void;
        pass: (seconds: number) => void;
    } {
        const state = $state<{ seen: NudgeSight | null }>({ seen: first });
        let offeredAt: (seat: number) => boolean = () => false;
        stop = $effect.root(() => {
            offeredAt = nudgeOffer(() => state.seen);
        });
        flushSync();
        return {
            offered: (seat = AWAITED) => offeredAt(seat),
            sees: (next) => {
                state.seen = next;
                flushSync();
            },
            pass: (seconds) => {
                vi.advanceTimersByTime(seconds * MILLISECONDS_PER_SECOND);
                flushSync();
            },
        };
    }

    it("is offered a minute after the page saw the chair, and not a second before", () => {
        const { offered, pass } = page(at(7, mayNudge()));

        pass(ASK_AGAIN_AFTER - 1);
        const before = offered();
        pass(1);

        expect([before, offered()]).toEqual([false, true]);
    });

    it.each([
        { name: "a new version", next: at(8, mayNudge()) },
        { name: "a new count of nudges", next: at(7, mayNudge(1)) },
    ])("is taken back at $name and offered anew a minute later", ({ next }) => {
        const { offered, sees, pass } = page(at(7, mayNudge()));
        pass(ASK_AGAIN_AFTER);

        sees(next);
        const taken = offered();
        pass(ASK_AGAIN_AFTER - 1);
        const early = offered();
        pass(1);

        expect([taken, early, offered()]).toEqual([false, false, true]);
    });

    it.each([
        { name: "a viewer who may not nudge", nudge: { nudges: 0, may_nudge: false, by_name: null } },
        { name: "anyone at a chair nobody has to nudge", nudge: null },
    ])("is never offered to $name", ({ nudge }) => {
        const { offered, pass } = page(at(7, nudge));

        pass(ASK_AGAIN_AFTER);

        expect(offered()).toBe(false);
    });

    it("keeps one chair's minute running while another chair is nudged", () => {
        const { offered, sees, pass } = page(at(7, mayNudge(), mayNudge()));
        pass(ASK_AGAIN_AFTER - 1);

        sees(at(7, mayNudge(), mayNudge(1)));
        pass(1);

        expect([offered(AWAITED), offered(OTHER)]).toEqual([true, false]);
    });

    it("starts every minute anew for a table seen again after none", () => {
        const { offered, sees, pass } = page(at(7, mayNudge()));
        pass(ASK_AGAIN_AFTER);

        sees(null);
        sees(at(7, mayNudge()));
        const again = offered();
        pass(ASK_AGAIN_AFTER);

        expect([again, offered()]).toEqual([false, true]);
    });

    it("offers nothing once the page that offered it is gone", () => {
        const { offered, pass } = page(at(7, mayNudge()));
        pass(ASK_AGAIN_AFTER - 1);

        stop?.();
        stop = undefined;
        pass(1);

        expect(offered()).toBe(false);
    });
});
