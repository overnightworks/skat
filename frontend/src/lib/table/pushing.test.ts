import { describe, expect, it } from "vitest";
import { FOREHAND, MIDDLEHAND, WATCHER, table } from "#lib/pushView.fixtures.ts";
import { pushScene } from "./pushing.ts";

describe("the tray of the seat on turn before a Ramsch", () => {
    it("offers take and push, and no Grand Hand at a table that does not allow it", () => {
        expect(pushScene(table(FOREHAND, "choosing", {}, "off"), 0, false)).toEqual({
            stage: "choosing",
            grandHand: false,
            picked: 0,
            mayPutBack: false,
            busy: false,
        });
    });

    it("offers Grand Hand beside them at a table that allows it", () => {
        expect(pushScene(table(FOREHAND, "choosing", {}, "allowed"), 0, false)?.grandHand).toBe(true);
    });

    it("draws the put-back once the skat is taken, with Grand Hand gone", () => {
        const scene = pushScene(table(FOREHAND, "discarding", {}, "allowed"), 1, false);

        expect(scene).toMatchObject({ stage: "discarding", grandHand: false, picked: 1 });
    });

    it.each([
        { picked: 1, busy: false, may: false },
        { picked: 2, busy: false, may: true },
        { picked: 2, busy: true, may: false },
    ])("lets the put-back go: $may with $picked picked and busy $busy", ({ picked, busy, may }) => {
        expect(pushScene(table(FOREHAND, "discarding"), picked, busy)?.mayPutBack).toBe(may);
    });

    it("tells that a step is under way", () => {
        expect(pushScene(table(FOREHAND, "choosing"), 0, true)?.busy).toBe(true);
    });

    it.each([
        ["a seat that is not on turn", table(MIDDLEHAND, "choosing")],
        ["a person with no chair", table(WATCHER, "choosing")],
        ["a table past the stage", table(FOREHAND, "choosing", { pushing: null })],
    ])("draws no tray for %s", (_viewer, shown) => {
        expect(pushScene(shown, 0, false)).toBeNull();
    });
});
