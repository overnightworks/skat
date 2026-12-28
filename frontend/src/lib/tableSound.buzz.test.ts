import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MOTION_SETS, type MotionSetId } from "./motionSets.ts";
import { earliest, KONTRA_SAID, OWN_SEAT, soundAt, tableSeenFrom } from "./tableSound.fixtures.ts";
import { FakePort } from "../testing/fakePort.ts";
import { stubBrowser } from "../testing/stubBrowser.ts";

describe("the buzz of a word of Kontra", () => {
    beforeEach(() => {
        vi.useFakeTimers();
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    it.each(Object.keys(MOTION_SETS) as MotionSetId[])(
        "buzzes once at the instant the word's sound plays in the set %s, and not before",
        (motion) => {
            const port = new FakePort();
            const sound = soundAt(port, { motion, vibration: true });
            sound.forCues([KONTRA_SAID], tableSeenFrom(OWN_SEAT));

            sound.buzzForWord();
            vi.advanceTimersByTime(earliest(port) * 1000 - 1);
            const before = port.vibrations.length;
            vi.advanceTimersByTime(1000);

            expect(earliest(port)).toBeGreaterThan(0);
            expect([before, port.vibrations.length]).toEqual([0, 1]);
            expect(port.vibrations[0]?.reduce((sum, each) => sum + each, 0)).toBeGreaterThan(0);
        },
    );

    it("buzzes at once while the table does not move, even while muted", () => {
        const port = new FakePort();

        soundAt(port, { vibration: true, muted: true }).buzzForWord();

        expect(port.vibrations).toHaveLength(1);
    });

    it.each([{ motion: undefined }, { motion: "verspielt" as const }])(
        "never buzzes while vibration is off: $motion",
        ({ motion }) => {
            const port = new FakePort();

            soundAt(port, { motion }).buzzForWord();
            vi.runAllTimers();

            expect(port.vibrations).toEqual([]);
        },
    );
});

describe("the page's buzz", () => {
    beforeEach(() => {
        vi.resetModules();
    });

    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("buzzes a device that can vibrate for a word once the player switched vibration on", async () => {
        const buzz = vi.fn();
        stubBrowser({ reducedMotion: true, stored: JSON.stringify({ vibration: true }), vibrate: buzz });
        const { buzzForWord } = await import("./tableSound.ts");

        buzzForWord();

        expect(buzz).toHaveBeenCalledOnce();
    });
});
