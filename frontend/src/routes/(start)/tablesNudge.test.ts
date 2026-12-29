import { afterEach, describe, expect, it, vi } from "vitest";
import { chairWith, TABLE_ID, tableWith } from "#lib/table.fixtures.ts";
import { words } from "#lib/words.ts";
import { TABLE_NUDGE_SUFFIX, TABLES_PATH } from "#lib/wire.ts";
import { nudgedNote, nudgeSeat, type Nudge } from "./nudge.ts";
import type { Chair, Table } from "./tables.ts";

const OWN_SEAT = 1;
const AWAITED_SEAT = 2;

const chairOf = (seat: number, nudge: Nudge | null): Chair =>
    chairWith(seat, { occupant_name: seat === OWN_SEAT ? "Felix" : "Nova", is_mine: seat === OWN_SEAT, nudge });
const tableAt = (version: number, ownNudge: Nudge | null): Table =>
    tableWith({ version, chairs: [chairOf(OWN_SEAT, ownNudge), chairOf(AWAITED_SEAT, null)] });
const nudgedBy = (name: string, nudges = 1): Nudge => ({ nudges, may_nudge: false, by_name: name });

describe("a nudge sent from the page", () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("posts the version, the seat and the nudges the page saw to the table's nudge path", async () => {
        const fetcher = vi.fn().mockResolvedValue(Response.json(tableAt(4, null)));
        vi.stubGlobal("fetch", fetcher);

        await nudgeSeat(TABLE_ID, 4, AWAITED_SEAT, 1);

        const [path, init] = fetcher.mock.calls[0] as [string, RequestInit];
        expect([path, init.method, JSON.parse(init.body as string)]).toEqual([
            `${TABLES_PATH}/${TABLE_ID}${TABLE_NUDGE_SUFFIX}`,
            "POST",
            { version: 4, seat: AWAITED_SEAT, nudges: 1 },
        ]);
    });

    it("is answered as a failure, never as a note, when the server refuses it as too early", async () => {
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ reason: "too-early" }, { status: 409 })));

        expect(await nudgeSeat(TABLE_ID, 4, AWAITED_SEAT, 0)).toEqual({ kind: "failed" });
    });
});

describe("the note of a nudge of the viewer's own chair", () => {
    const stroke = (name: string) => ({
        text: `${name} ${words["table.nudgesYou"]}`,
        initials: [name.slice(0, 1)],
        seat: null,
        occupied: false,
    });

    it.each([
        ["the first nudge arrives", tableAt(4, null), tableAt(4, nudgedBy("Anna")), "Anna"],
        ["a second nudge arrives", tableAt(4, nudgedBy("Anna")), tableAt(4, nudgedBy("Ben", 2)), "Ben"],
        ["a nudge arrives at the next version", tableAt(4, nudgedBy("Anna")), tableAt(5, nudgedBy("Ben")), "Ben"],
    ])("names the nudger when %s", (_case, before, after, name) => {
        expect(nudgedNote(before, after)).toEqual(stroke(name));
    });

    it.each([
        ["nobody nudged", tableAt(4, null), tableAt(4, null)],
        ["the table moved on without a nudge", tableAt(4, nudgedBy("Anna")), tableAt(5, null)],
        ["the nudge was already seen", tableAt(4, nudgedBy("Anna")), tableAt(4, nudgedBy("Anna"))],
    ])("is nothing when %s", (_case, before, after) => {
        expect(nudgedNote(before, after)).toBeNull();
    });
});
