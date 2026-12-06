// @vitest-environment jsdom
import { mount, unmount } from "svelte";
import { loadKitWords, type KitWords } from "overnightworks-design/words";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { seatRefusalLine, seatRefusalOf, type SeatRefusal, type SeatRefusalLine } from "#lib/seatRefusal.ts";
import SeatRefusalText from "#lib/ui/SeatRefusalText.svelte";
import type { RefusalAnswer } from "#lib/wire.ts";

describe("the sentence of a refused chair", () => {
    let kitWords: KitWords;
    let mounted: ReturnType<typeof mount> | undefined;

    beforeAll(async () => {
        kitWords = await loadKitWords("de");
    });

    afterEach(async () => {
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
    });

    function show(refusal: SeatRefusal): SeatRefusalLine {
        const line = seatRefusalLine(refusal, kitWords);
        if (line === null) throw new Error("a refusal has a line");
        mounted = mount(SeatRefusalText, { target: document.body, props: { line } });
        return line;
    }

    it("links the marked word of the agent's sentence to the page where she says yes", () => {
        show({ kind: "not-known-yes", choiceUrl: "/choice" });

        expect(document.querySelector("a")?.getAttribute("href")).toBe("/choice");
        expect(document.querySelector("a")?.textContent).not.toBe("");
    });

    it("draws the sentence of unavailable agents without a link", () => {
        show({ kind: "agents-unavailable" });

        expect(document.querySelector("a")).toBeNull();
        expect(document.body.textContent).toBe(kitWords["seatRefusal.agentsUnavailable"]);
    });

    it.each<[string, SeatRefusal]>([
        ["the sentence with a marked word", { kind: "not-known-yes", choiceUrl: "/choice" }],
        ["the sentence without a link", { kind: "agents-unavailable" }],
    ])("says aloud what it draws for %s", (_name, refusal) => {
        const line = show(refusal);

        expect(line.text).not.toBe("");
        expect(line.text).toBe(document.body.textContent);
    });

    it("has no line without a refusal", () => {
        expect(seatRefusalLine(null, kitWords)).toBeNull();
    });

    it.each<[string, RefusalAnswer]>([
        ["another reason", { reason: "seat-taken", holder_name: "Anna" }],
        ["an agent at the table but no page to say yes", { reason: "not-everyone-agreed", holder_name: null }],
    ])("reads no refusal from %s", (_name, answer) => {
        expect(seatRefusalOf(answer)).toBeNull();
    });
});
