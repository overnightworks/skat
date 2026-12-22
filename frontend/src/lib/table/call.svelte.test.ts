// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { call, endCall, greetedByCall, showThrough } from "./call.svelte.ts";

afterEach(endCall);

describe("the call the page lies framed in", () => {
    it("is no frame while the page is the top window", () => {
        expect(call.framed).toBe(false);
    });

    it("shows the chairs through that the call placed, and shuts a chair that is no longer among them", () => {
        showThrough(new Set([0, 1, 3]));

        showThrough(new Set([3, 2]));

        expect([...call.seeThrough].toSorted()).toEqual([2, 3]);
    });

    it("ends with nobody greeted and no chair shown through", () => {
        greetedByCall();
        showThrough(new Set([1]));

        endCall();

        expect([call.greeted, call.seeThrough.size]).toEqual([false, 0]);
    });
});
