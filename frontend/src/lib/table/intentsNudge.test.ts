import { afterEach, describe, expect, it, vi } from "vitest";
import { EVERY_HAND_DEALT, MIDDLEHAND, table as dealtTable } from "#lib/cues.fixtures.ts";
import { TABLE_NUDGE_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { surfaceIntents } from "./intents.ts";
import { answerWith, requests } from "./tableAnswer.fixtures.ts";

// A table at `version` that lets the viewer nudge the middlehand, who was nudged `nudges` times at this version.
function tableToNudge(version: number, nudges: number): Table {
    const dealt = dealtTable(version, EVERY_HAND_DEALT);
    const chairs = dealt.chairs.map((chair) =>
        chair.seat === MIDDLEHAND ? { ...chair, nudge: { nudges, may_nudge: true, by_name: null } } : chair,
    );
    return { ...dealt, chairs };
}

describe("the nudge through the intents", () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("sends the version the table shows, the chair and the nudges its chair counts to the table's nudge path", () => {
        const table = tableToNudge(7, 1);
        answerWith(table);

        surfaceIntents(table).nudge(MIDDLEHAND);

        expect(requests()).toEqual([
            {
                path: `${TABLES_PATH}/${table.id}${TABLE_NUDGE_SUFFIX}`,
                body: { version: 7, seat: MIDDLEHAND, nudges: 1 },
            },
        ]);
    });
});
