import { describe, expect, it } from "vitest";
import type { DecidingTrick } from "#lib/closingHand.ts";
import { awaitedNames, weiterBar } from "#lib/result.ts";
import { LOST_GAME, NOBODY, ramschResult, table, WON_GAME } from "#lib/result.fixtures.ts";
import { GIVEN_UP_SHEET, seriesAt } from "#lib/series.fixtures.ts";
import { gameSheetView } from "#lib/gameSheet.ts";
import { words } from "#lib/words.ts";
import { cardName, type Table } from "../../routes/(start)/tables.ts";
import { NO_RESULT_INPUT, resultScene, type ResultInput } from "./result.ts";

const ORDINAL = WON_GAME.ordinal;

function input(changes: Partial<ResultInput> = {}): ResultInput {
    return { ...NO_RESULT_INPUT, ...changes };
}

const DECIDING: DecidingTrick = {
    ordinal: ORDINAL,
    declarerWon: true,
    trick: {
        number: 7,
        cards: [
            { card: { suit: "kreuz", rank: "jack" }, by: { seat: 1, name: "player 1", typed: true, initial: "p" } },
            { card: { suit: "herz", rank: "ace" }, by: { seat: 2, name: "player 2", typed: true, initial: "q" } },
            { card: { suit: "pik", rank: "seven" }, by: { seat: 3, name: "player 3", typed: true, initial: "r" } },
        ],
        taker: { seat: 1, name: "player 1", typed: true, initial: "p" },
        points: "14",
        side: "opponents",
    },
};

describe("the result's course", () => {
    const inSeries = (changes: Partial<Table> = {}): Table => ({ ...table(2, {}), series: seriesAt(), ...changes });

    it("holds the game's sheet under the heading that names it, with no eyes bar beside the card's own", () => {
        const read = { view: gameSheetView(GIVEN_UP_SHEET, "grand"), failed: false };

        const scene = resultScene(inSeries(), input({ course: read }));

        expect(scene?.course).toMatchObject({ name: words["result.course"], course: { view: read.view, eyes: false } });
    });

    it("says a sheet that could not be read in the course's place", () => {
        const scene = resultScene(inSeries(), input({ course: { view: null, failed: true } }));

        expect(scene?.course?.course).toMatchObject({ view: null, note: words["table.sheetFailed"], failed: true });
    });

    it("is none where no series lists the game", () => {
        expect(resultScene(table(2, {}), input())?.course).toBeNull();
    });

    it("holds the sheet of a Ramsch too", () => {
        const ramsch = { ...inSeries(), result: ramschResult([40, 40, 40], [-40, 0, 0], {}) } as Table;

        expect(resultScene(ramsch, input())?.course?.name).toBe(words["result.course"]);
    });
});

describe("the result's scene", () => {
    it("is none while no result stands", () => {
        expect(resultScene(table(1, null), input())).toBeNull();
    });

    it("is none while the standings of the series stand", () => {
        const standing = { ...table(1, {}), series: seriesAt({ over: true, standings: [] }) };

        expect(resultScene(standing, input())).toBeNull();
    });

    it("is none while a proposal to end the series stands", () => {
        const proposal = { proposer_seat: 2, agreed_seats: [2], answer_by: "2026-11-19T12:01:00Z" };

        expect(resultScene({ ...table(1, {}), series: seriesAt({ end_proposal: proposal }) }, input())).toBeNull();
    });

    it("returns with „Weiter“ once the proposal to end the series was refused", () => {
        const refused = { ...table(1, {}), series: seriesAt({ end_refused_seats: [2] }) };

        expect(resultScene(refused, input())?.weiter).toEqual({
            kind: "tap",
            word: words["table.weiter"],
            pressable: true,
        });
    });

    it("carries the declared card for the viewer, named as a region", () => {
        const scene = resultScene(table(2, {}), input());

        expect(scene).toMatchObject({
            name: words["result.cardName"],
            card: { kind: "declared", view: { word: words["result.won"], score: "+36" } },
        });
    });

    it("ticks every tag of a Ramsch's card and holds the matadors of a declared game's", () => {
        const ramsch: Table = {
            ...table(1, null),
            result: ramschResult([20, 14, 86], [0, 0, -86], { jungfrau: true }),
        };

        expect([resultScene(ramsch, input())?.chips, resultScene(table(2, {}), input())?.chips]).toEqual([
            [{ word: words["result.jungfrau"], ticked: true }],
            expect.arrayContaining([{ word: words["result.matadorsWith"](2), ticked: false }]),
        ]);
    });

    it("carries the Ramsch's card when a Ramsch ended the hand", () => {
        const ramsch: Table = { ...table(1, null), result: ramschResult([20, 14, 86], [0, 0, -86], {}) };

        expect(resultScene(ramsch, input())?.card).toMatchObject({ kind: "ramsch", view: { score: "−86" } });
    });

    it.each([
        { case: "a declared game", result: table(2, {}), game: words["game.kreuz"], word: words["result.won"] },
        {
            case: "a lost declared game",
            result: table(2, LOST_GAME),
            game: words["game.kreuz"],
            word: words["result.lost"],
        },
    ])("says the heading, the game and the score of $case", ({ result, game, word }) => {
        const score = result.result?.kind === "declared" ? result.result.score : 0;

        expect(resultScene(result, input())?.sentence).toBe(
            [word, game, score < 0 ? `−${String(-score)}` : `+${String(score)}`].join(", "),
        );
    });

    it("says the Ramsch's heading, the Ramsch and the score", () => {
        const ramsch: Table = { ...table(1, null), result: ramschResult([20, 14, 86], [0, 0, -86], {}) };

        expect(resultScene(ramsch, input())?.sentence).toBe(
            [words["result.loses"]({ name: "player 3" }), words["game.ramsch"], "−86"].join(", "),
        );
    });
});

describe("what the page saw of the result", () => {
    it.each([
        { case: "appeared while the page watched", counted: ORDINAL, appeared: true },
        { case: "stood when the page opened", counted: null, appeared: false },
        { case: "is another than the one that appeared", counted: ORDINAL + 1, appeared: false },
    ])("marks the result as appeared only when it $case", ({ counted, appeared }) => {
        expect(resultScene(table(2, {}), input({ counted }))?.appeared).toBe(appeared);
    });

    it("says the sentence only while its own ordinal stands", () => {
        expect(resultScene(table(2, {}), input({ said: ORDINAL }))?.said).toBe(true);
        expect(resultScene(table(2, {}), input({ said: null }))?.said).toBe(false);
        expect(resultScene(table(2, {}), input({ said: ORDINAL + 1 }))?.said).toBe(false);
    });

    it("draws the trick that decided the game early, with each card, its player and the taker's seal", () => {
        const deciding = resultScene(table(2, {}), input({ still: DECIDING }))?.deciding;

        expect(deciding?.name).toBe(words["result.decidingTrick"]);
        expect(deciding?.cards).toEqual([
            {
                seat: 1,
                card: { suit: "kreuz", rank: "jack" },
                name: cardName({ suit: "kreuz", rank: "jack" }),
                player: "p",
                typed: true,
                took: true,
                seal: "won",
            },
            {
                seat: 2,
                card: { suit: "herz", rank: "ace" },
                name: cardName({ suit: "herz", rank: "ace" }),
                player: "q",
                typed: true,
                took: false,
                seal: null,
            },
            {
                seat: 3,
                card: { suit: "pik", rank: "seven" },
                name: cardName({ suit: "pik", rank: "seven" }),
                player: "r",
                typed: true,
                took: false,
                seal: null,
            },
        ]);
    });

    it("seals the taker's card lost when the declarer lost, and not at all in a Ramsch", () => {
        const lost = resultScene(table(2, LOST_GAME), input({ still: { ...DECIDING, declarerWon: false } }));

        expect(lost?.deciding?.cards[0]?.seal).toBe("lost");
    });

    it("draws no deciding trick of another result or of a Ramsch", () => {
        const ramsch: Table = { ...table(1, null), result: ramschResult([20, 14, 86], [0, 0, -86], {}) };

        expect(resultScene(table(2, {}), input({ still: { ...DECIDING, ordinal: ORDINAL + 1 } }))?.deciding).toBeNull();
        expect(
            resultScene(ramsch, input({ still: { ...DECIDING, ordinal: ramsch.result?.ordinal ?? 0 } }))?.deciding,
        ).toBeNull();
    });
});

describe("the Weiter key", () => {
    it("is none for a watcher", () => {
        expect(resultScene(table(NOBODY, {}), input())?.weiter).toBeNull();
    });

    it("taps „Weiter“ until the viewer has tapped", () => {
        expect(resultScene(table(1, {}), input())?.weiter).toEqual({
            kind: "tap",
            word: words["table.weiter"],
            pressable: true,
        });
    });

    it("stays off while the tap is under way from this version", () => {
        const tapped = table(1, {});

        expect(resultScene(tapped, input({ sentFrom: tapped.version }))?.weiter).toMatchObject({ pressable: false });
        expect(resultScene(tapped, input({ sentFrom: tapped.version - 1 }))?.weiter).toMatchObject({ pressable: true });
    });

    it("waits for the others by name once the viewer has tapped", () => {
        const tapped = table(1, {}, { 1: { ready: true } });

        expect(resultScene(tapped, input())?.weiter).toEqual(weiterBar(tapped));
        expect(resultScene(tapped, input())?.weiter).toEqual({
            kind: "wait",
            text: words["table.waitingFor"]({ names: "player 2 und player 3" }),
        });
    });

    it("taps again after a failed deal, even while the tap is under way", () => {
        const everyoneReady = { 1: { ready: true }, 2: { ready: true }, 3: { ready: true } };
        const failed = table(1, {}, everyoneReady);

        expect(awaitedNames(failed.chairs)).toEqual([]);
        expect(resultScene(failed, input({ sentFrom: failed.version }))?.weiter).toMatchObject({
            kind: "tap",
            pressable: true,
        });
    });

    it("names „Neue Serie“ after the series' last game", () => {
        const last = { ...table(1, {}), series: seriesAt({ over: true }) };

        expect(resultScene(last, input())?.weiter).toMatchObject({ kind: "tap", word: words["table.newSeries"] });
    });
});

describe("the „immer weiter“ switch", () => {
    it("is none for a watcher and after the series' last game", () => {
        const last = { ...table(1, {}), series: seriesAt({ over: true }) };

        expect([resultScene(table(NOBODY, {}), input())?.always, resultScene(last, input())?.always]).toEqual([
            null,
            null,
        ]);
    });

    it.each([
        ["off while the chair holds no word", {}, false],
        ["on while the chair holds the word", { 1: { continues: true } }, true],
    ])("stands %s", (_name, changes, on) => {
        expect(resultScene(table(1, {}, changes), input())?.always).toEqual({ name: words["table.always"], on });
    });
});
