import { describe, expect, it } from "vitest";
import { closedWords } from "#lib/closed.ts";
import { table } from "#lib/result.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Ended, Outcome } from "../../routes/(start)/tables.ts";
import { faceOf, pageSentence, pageStateOf } from "./pageState.ts";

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
const RUNNING_TABLE = table(1, null);
const RUNNING: Outcome = { kind: "table", table: RUNNING_TABLE };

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

    it("gives an ended table that finished a game its standings and the id its games are read for", () => {
        const outcome: Outcome = { kind: "table", table: { ...table(1, null), ended: PLAYED } };

        expect(pageStateOf(outcome)).toEqual({
            kind: "closed",
            tableId: RUNNING_TABLE.id,
            heading: words["closed.seriesEnded"],
            sub: words["table.seriesGames"](36),
            rows: [expect.objectContaining({ place: 1, name: "Anna", total: "502", winner: true })],
        });
    });

    it.each<[string, Outcome]>([
        ["a running table", RUNNING],
        ["a chair another person took", { kind: "taken", holder: "Anna" }],
    ])("is none for %s", (_name, outcome) => {
        expect(pageStateOf(outcome)).toBeNull();
    });
});

describe("the face a look draws", () => {
    it("is the running table", () => {
        expect(faceOf(RUNNING)).toEqual({ kind: "table", table: RUNNING_TABLE });
    });

    it.each<[string, Outcome | null]>([
        ["loading", null],
        ["an unknown id", { kind: "missing" }],
        ["a failed load", { kind: "failed" }],
        ["an ended table without games", { kind: "table", table: { ...table(1, null), ended: NO_GAME } }],
        ["an ended table with games", { kind: "table", table: { ...table(1, null), ended: PLAYED } }],
    ])("is the page's state for %s", (_name, outcome) => {
        expect(faceOf(outcome)).toEqual({ kind: "page", state: pageStateOf(outcome) });
    });

    it("is none for a chair another person took, which stays on today's surface", () => {
        expect(faceOf({ kind: "taken", holder: "Anna" })).toBeNull();
    });
});

describe("what the page says aloud of its state", () => {
    it.each<[string, Outcome | null, string | null]>([
        ["nothing while it loads", null, null],
        ["the heading of an unknown id", { kind: "missing" }, words["closed.notFound"]],
        [
            "the heading and the hint of a failed load",
            { kind: "failed" },
            `${words["table.loadFailed"]}. ${words["table.loadFailedHint"]}`,
        ],
        [
            "the reason an ended table closed",
            { kind: "table", table: { ...table(1, null), ended: NO_GAME } },
            closedWords(NO_GAME),
        ],
        [
            "the heading and the games' count of an ended table that finished games",
            { kind: "table", table: { ...table(1, null), ended: PLAYED } },
            `${words["closed.seriesEnded"]}. ${words["table.seriesGames"](36)}`,
        ],
    ])("is %s", (_name, outcome, sentence) => {
        const state = pageStateOf(outcome);

        expect(state === null ? undefined : pageSentence(state)).toBe(sentence);
    });
});
