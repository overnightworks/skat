// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DecidingTrick } from "#lib/closingHand.ts";
import { LOST_GAME, table } from "#lib/result.fixtures.ts";
import { NO_RESULT_INPUT, resultScene, type ResultInput } from "#lib/table/result.ts";
import { words } from "#lib/words.ts";
import Result_ from "./Result.svelte";

const DECIDING: DecidingTrick = {
    ordinal: 3,
    declarerWon: true,
    trick: {
        number: 7,
        cards: [
            { card: { suit: "kreuz", rank: "jack" }, by: { seat: 1, name: "player 1", initial: "p" } },
            { card: { suit: "herz", rank: "ace" }, by: { seat: 2, name: "player 2", initial: "q" } },
        ],
        taker: { seat: 2, name: "player 2", initial: "q" },
        points: "14",
        side: "declarer",
    },
};

describe("the lamp look's result sheet", () => {
    let mounted: ReturnType<typeof mount> | undefined;

    afterEach(async () => {
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
    });

    function show(
        changes: NonNullable<Parameters<typeof table>[1]>,
        input: Partial<ResultInput> = {},
        chairChanges: Parameters<typeof table>[2] = {},
    ): { weiter: () => void } {
        const scene = resultScene(table(2, changes, chairChanges), { ...NO_RESULT_INPUT, ...input });
        const intents = { weiter: vi.fn() };
        mounted = mount(Result_, { target: document.body, props: { result: scene as never, intents } });
        flushSync();
        return intents;
    }

    const text = (selector: string): (string | null)[] =>
        [...document.querySelectorAll(selector)].map((found) => found.textContent.trim());

    it("stamps an ending a seat decided with that seat's face", () => {
        show({ ending: "given-up", ended_by_seat: 1 });

        expect(text(".stamp .by")).toEqual(["p"]);
    });

    it("stamps an overbid game with no face", () => {
        show({ overbid: true });

        expect([text(".stamp"), document.querySelectorAll(".stamp .by").length]).toEqual([
            [words["result.overbid"]],
            0,
        ]);
    });

    it("lists each word said on the score as a ticked chip", () => {
        show({ kontra: { steps: [{ word: "kontra", factor: 2 }] } });

        expect(document.querySelectorAll(".doublings .chip.ticked")).toHaveLength(1);
    });

    it.each([
        { name: "a won game", changes: {}, declarerWon: true, seal: "won" },
        { name: "a lost game", changes: LOST_GAME, declarerWon: false, seal: "lost" },
    ])("seals the card that took the deciding trick of $name", ({ changes, declarerWon, seal }) => {
        show(changes, { still: { ...DECIDING, declarerWon } });

        expect(
            [...document.querySelectorAll(".deciding .seal")].map((found) => found.classList.contains(seal)),
        ).toEqual([true]);
        expect(document.querySelectorAll(".deciding .dealt")).toHaveLength(2);
    });

    it("presses the key that goes on", () => {
        const intents = show({});

        document.querySelector<HTMLButtonElement>("button.weiter")?.click();

        expect(intents.weiter).toHaveBeenCalledOnce();
    });

    it("says who the table waits for once the own seat is ready", () => {
        show({}, {}, { 2: { ready: true } });

        expect(document.querySelectorAll("button.weiter")).toHaveLength(0);
        expect(document.querySelectorAll("p.waiting")).toHaveLength(1);
    });
});
