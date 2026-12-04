import { describe, expect, it } from "vitest";
import { cuesBetween, type Cue } from "#lib/cues.ts";
import { chairsWithCards, FOREHAND, MIDDLEHAND, REARHAND, table } from "#lib/cues.fixtures.ts";
import type { Card, GiveUp, Table } from "../routes/(start)/tables.ts";

const KARO_JACK: Card = { suit: "karo", rank: "jack" };

describe("the moment both opponents refused a give-up", () => {
    // The declarer at MIDDLEHAND asked and FOREHAND said no; REARHAND's no clears the request.
    const firstNo: GiveUp = { asking_seat: MIDDLEHAND, declined_seat: FOREHAND, refusal_demands: null };
    const standing = table(5, [8, 8, 8], { current: [], giveUp: firstNo });
    const refused: Cue = { kind: "give-up-refused", seats: [FOREHAND, REARHAND], demands: "none" };

    it("is the update that clears the declarer's request after the first no and changes nothing else", () => {
        expect(cuesBetween(standing, table(6, [8, 8, 8], { current: [] }))).toEqual([refused]);
    });

    it.each([
        {
            name: "the first no, which keeps the request",
            previous: table(4, [8, 8, 8], {
                current: [],
                giveUp: { asking_seat: MIDDLEHAND, declined_seat: null, refusal_demands: null },
            }),
            next: standing,
        },
        {
            name: "a card of the declarer, which takes the request back",
            previous: standing,
            next: table(6, [8, 7, 8], { current: [{ seat: MIDDLEHAND, card: KARO_JACK }] }),
        },
        {
            name: "a yes, which ends the hand",
            previous: standing,
            next: { ...table(6, [8, 8, 8]), hand: null },
        },
        {
            name: "a chair that changed hands",
            previous: standing,
            next: {
                ...table(6, [8, 8, 8], { current: [] }),
                chairs: chairsWithCards([8, 8, 8]).map((chair) =>
                    chair.seat === REARHAND ? { ...chair, occupant_name: "newcomer" } : chair,
                ),
            },
        },
        {
            name: "the declarer's no to an opponent's request",
            previous: table(4, [8, 8, 8], {
                current: [],
                giveUp: { asking_seat: FOREHAND, declined_seat: null, refusal_demands: null },
            }),
            next: table(5, [8, 8, 8], { current: [] }),
        },
        {
            name: "a reload or a reconnect, which knows no table before",
            previous: undefined,
            next: table(6, [8, 8, 8], { current: [] }),
        },
        {
            name: "an update that keeps the request",
            previous: standing,
            next: table(6, [8, 8, 8], { current: [], giveUp: firstNo }),
        },
    ] satisfies { name: string; previous: Table | undefined; next: Table }[])("is not $name", ({ previous, next }) => {
        expect(cuesBetween(previous, next).some((cue) => cue.kind === "give-up-refused")).toBe(false);
    });
});

describe("the moment the declarer refused an offer", () => {
    // FOREHAND gave up and the offer names Schneider; the declarer at MIDDLEHAND answers it.
    const offer: GiveUp = { asking_seat: FOREHAND, declined_seat: null, refusal_demands: "schneider" };
    const standing = table(5, [8, 8, 8], { current: [], giveUp: offer, answerers: [MIDDLEHAND] });
    const refused = table(6, [8, 8, 8], { current: [], demanded: "schneider" });

    it("names the declarer and the level the refusal demands", () => {
        expect(cuesBetween(standing, refused)).toEqual([
            { kind: "give-up-refused", seats: [MIDDLEHAND], demands: "schneider" },
        ]);
    });

    it.each([
        { name: "a partner's no, which raises no level", next: table(6, [8, 8, 8], { current: [] }) },
        {
            name: "a yes, which ends the hand",
            next: { ...table(6, [8, 8, 8], { demanded: "schneider" }), hand: null },
        },
        {
            name: "a card of the declarer, which takes the request back",
            next: table(6, [8, 7, 8], {
                current: [{ seat: MIDDLEHAND, card: KARO_JACK }],
                demanded: "schneider",
            }),
        },
        { name: "an update that keeps the offer", next: table(6, [8, 8, 8], { current: [], giveUp: offer }) },
    ] satisfies { name: string; next: Table }[])("is not $name", ({ next }) => {
        expect(cuesBetween(standing, next).some((cue) => cue.kind === "give-up-refused")).toBe(false);
    });
});
