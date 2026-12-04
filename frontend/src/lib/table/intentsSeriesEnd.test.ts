import { afterEach, describe, expect, it, vi } from "vitest";
import { seriesAt, tableBetweenGames } from "#lib/series.fixtures.ts";
import {
    TABLE_NEW_SERIES_SUFFIX,
    TABLE_NEXT_SETTINGS_SUFFIX,
    TABLE_SERIES_END_AGREE_SUFFIX,
    TABLE_SERIES_END_REFUSE_SUFFIX,
    TABLE_STOP_PLAYING_SUFFIX,
} from "#lib/wire.ts";
import type { Options, Table } from "../../routes/(start)/tables.ts";
import { surfaceIntents } from "./intents.ts";
import { cancelNextSeries, nextSeries } from "./nextSeries.svelte.ts";
import { resetStepSent } from "./stepSent.svelte.ts";
import { afterSending, answerWith, requests } from "./tableAnswer.fixtures.ts";

const OFFICIAL: Options = {
    show_running_points: false,
    kontra: null,
    bock: null,
    ramsch: null,
    give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
};

const ANSWER_SUFFIXES = { agree: TABLE_SERIES_END_AGREE_SUFFIX, refuse: TABLE_SERIES_END_REFUSE_SUFFIX };

const BETWEEN_GAMES = tableBetweenGames(1, seriesAt());
const ENDED: Table = {
    ...tableBetweenGames(1, seriesAt({ over: true, standings: [] })),
    options: OFFICIAL,
};

describe("the series' end through the intents", () => {
    afterEach(() => {
        resetStepSent();
        cancelNextSeries();
        vi.unstubAllGlobals();
    });

    it("proposes the end as a yes to it", async () => {
        answerWith(BETWEEN_GAMES);

        surfaceIntents(BETWEEN_GAMES).seriesEnd.propose();
        await afterSending();

        expect(requests().map(({ path }) => path.endsWith(TABLE_SERIES_END_AGREE_SUFFIX))).toEqual([true]);
    });

    it.each(["agree", "refuse"] as const)("sends the answer %s to the proposal", async (answer) => {
        answerWith(BETWEEN_GAMES);

        surfaceIntents(BETWEEN_GAMES).seriesEnd.answer(answer);
        await afterSending();

        expect(requests().map(({ path }) => path.endsWith(ANSWER_SUFFIXES[answer]))).toEqual([true]);
    });

    it("stops the table once, however often the key is tapped", async () => {
        answerWith(ENDED);
        const { stop } = surfaceIntents(ENDED).seriesEnd;

        stop();
        stop();
        await afterSending();

        expect(requests().map(({ path }) => path.endsWith(TABLE_STOP_PLAYING_SUFFIX))).toEqual([true]);
    });

    it("starts the new series through the key that goes on", async () => {
        answerWith(ENDED);

        surfaceIntents(ENDED).weiter();
        await afterSending();

        expect(requests().map(({ path }) => path.endsWith(TABLE_NEW_SERIES_SUFFIX))).toEqual([true]);
    });

    it("opens the next series' sheet from the settings the table holds, and closes it", () => {
        const { next } = surfaceIntents(ENDED).seriesEnd;

        next.open();
        const opened = nextSeries.changing;
        next.cancel();

        expect([opened?.series, opened?.initial.game_count, nextSeries.changing]).toEqual([1, 36, null]);
    });

    it("saves the open sheet's settings as a seat command and closes the sheet", async () => {
        answerWith(ENDED);
        const { next } = surfaceIntents(ENDED).seriesEnd;
        next.open();

        const outcome = await next.save("command-1", 48, undefined);

        expect([outcome.kind, requests().map(({ path }) => path.endsWith(TABLE_NEXT_SETTINGS_SUFFIX)), nextSeries.changing]).toEqual([
            "table",
            [true],
            null,
        ]);
    });

    it("opens no sheet for a watcher, who may only read the next series", () => {
        const watcher = { ...ENDED, chairs: tableBetweenGames(0, null).chairs };

        surfaceIntents(watcher).seriesEnd.next.open();

        expect(nextSeries.changing).toBeNull();
    });
});
