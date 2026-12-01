import { describe, expect, it } from "vitest";
import { closedWords } from "#lib/closed.ts";
import { table } from "#lib/result.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Ended, Outcome } from "../../routes/(start)/tables.ts";
import { looksDraw, pageStateOf } from "./pageState.ts";

const NO_GAME: Ended = {
    reason: "empty",
    empty_seconds: 300,
    unplayed_days: null,
    closed_by_name: null,
    standings: null,
    game_count: null,
};
const PLAYED: Ended = {
    ...NO_GAME,
    standings: [{ display_name: "Anna", seat: 1, kind: "person", total: 502, won: 10, lost: 4, place: 1 }],
    game_count: 36,
};
const RUNNING: Outcome = { kind: "table", table: table(1, null) };

describe("the state of a page that shows no running table", () => {
    it("is loading until the table's load answered", () => {
        expect(pageStateOf(null)).toEqual({ kind: "loading" });
    });

    it("names an unknown id by the heading of a missing table", () => {
        expect(pageStateOf({ kind: "missing" })).toEqual({ kind: "missing", heading: words["closed.notFound"] });
    });

    it("names a load that failed by its heading and its hint", () => {
        expect(pageStateOf({ kind: "failed" })).toEqual({
            kind: "failed",
            heading: words["table.loadFailed"],
            hint: words["table.loadFailedHint"],
        });
    });

    it("names an ended table that finished no game by the reason it ended", () => {
        const outcome: Outcome = { kind: "table", table: { ...table(1, null), ended: NO_GAME } };

        expect(pageStateOf(outcome)).toEqual({ kind: "ended", heading: closedWords(NO_GAME) });
    });

    it.each<[string, Outcome]>([
        ["a running table", RUNNING],
        ["an ended table that finished a game", { kind: "table", table: { ...table(1, null), ended: PLAYED } }],
        ["a chair another person took", { kind: "taken", holder: "Anna" }],
    ])("is none for %s", (_name, outcome) => {
        expect(pageStateOf(outcome)).toBeNull();
    });
});

describe("whether a look draws the page", () => {
    it.each<[string, Outcome | null, boolean]>([
        ["loading", null, true],
        ["an unknown id", { kind: "missing" }, true],
        ["a failed load", { kind: "failed" }, true],
        ["a running table", RUNNING, true],
        ["an ended table without games", { kind: "table", table: { ...table(1, null), ended: NO_GAME } }, true],
        [
            "an ended table with standings, which stays on today's surface",
            { kind: "table", table: { ...table(1, null), ended: PLAYED } },
            false,
        ],
    ])("is %s: %s", (_name, outcome, drawn) => {
        expect(looksDraw(outcome)).toBe(drawn);
    });
});
