// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Pose } from "#lib/takt/timeline.ts";
import { drawnAt, laidAt, mark, playingOn, playOut, takeAllAway, type Drawn } from "./anchors.fixtures.ts";
import { TABLE, type Anchor } from "./anchors.ts";
import { markedAt, playAt, playPartsAt, rest, shakeAt, together, type Ending } from "./moments.ts";

const SLOT: Anchor = { role: "trick-slot", seat: 1 };
const TOP: Anchor = { role: "pile", seat: 1 };
const PLACE = { x: 200, y: 300, width: 64, turn: 0 };
const POSE: Pose = { x: 5, y: 7, turn: 0, wide: 1, tall: 1, opacity: 1 };
const moves = (): Pose => POSE;
const shows = (): number => 0.5;

afterEach(takeAllAway);

describe("the tracks of a timeline", () => {
    it("play on the parts of their names, a pose as a movement and a number as how much shows", () => {
        const laid = laidAt(SLOT, PLACE);

        playPartsAt(SLOT, { card: moves, shade: moves, rear: shows, name: shows }, 0.5);

        for (const moved of [laid.card, laid.shade]) {
            expect(moved.playing).toHaveLength(1);
            expect(moved.playing[0]?.frames[0]).toHaveProperty("transform");
        }
        for (const shown of [laid.rear, laid.name]) expect(shown.playing[0]?.frames[0]).toEqual({ opacity: 0.5 });
        expect(laid.rests.playing).toEqual([]);
    });

    it("play for the moment's length and rest where the look puts them once they end", () => {
        const laid = laidAt(SLOT, PLACE);

        playPartsAt(SLOT, { card: moves }, 0.5);

        expect(laid.card.playing[0]).toMatchObject({ milliseconds: 500, stays: false });
    });

    it("stay as they end when the moment is held", () => {
        const laid = laidAt(SLOT, PLACE);

        playPartsAt(SLOT, { card: moves, name: shows }, 0.5, { stays: true });

        expect([laid.card, laid.name].map((part) => part.playing[0]?.stays)).toEqual([true, true]);
    });

    it("play on nothing when their name is no part", () => {
        const laid = laidAt(SLOT, PLACE);
        const lifting = { card: moves, rim: shows, seal: moves };

        playPartsAt(SLOT, lifting, 0.5);

        expect(Object.values(laid).flatMap((drawn) => drawn.playing)).toEqual(laid.card.playing);
        expect(laid.card.playing).toHaveLength(1);
    });

    it("play on nothing where no look marked their part", () => {
        const card = drawnAt(PLACE);
        mark(card, SLOT, "card");

        playPartsAt(SLOT, { card: moves, name: shows }, 0.5);

        expect(card.playing).toHaveLength(1);
    });
});

describe("a track played at an anchor itself", () => {
    it("plays on what a look marked for the anchor", () => {
        const top = drawnAt(PLACE);
        mark(top, TOP);

        playAt(TOP, shows, 0.5, { stays: true });

        expect(top.playing).toEqual([expect.objectContaining({ milliseconds: 500, stays: true })]);
    });

    it("plays on nothing while no look marks the anchor", () => {
        const elsewhere = drawnAt(PLACE);
        mark(elsewhere, SLOT);

        playAt(TOP, shows, 0.5);

        expect(elsewhere.playing).toEqual([]);
    });
});

describe("the ending of what was played", () => {
    it("lets every part it played on rest", () => {
        const laid = laidAt(SLOT, PLACE);
        const end = playPartsAt(SLOT, { card: moves, shade: moves, rear: shows, name: shows }, 0.5, { stays: true });

        end();

        expect(Object.values(laid).flatMap((drawn) => drawn.playing)).toEqual([]);
    });

    it("lets what was marked for the anchor itself rest", () => {
        const top = drawnAt(PLACE);
        mark(top, TOP);
        const end = playAt(TOP, shows, 0.5, { stays: true });

        end();

        expect(top.playing).toEqual([]);
    });

    it("leaves what a look marks for the same anchor afterwards", () => {
        laidAt(SLOT, PLACE);
        const end = playPartsAt(SLOT, { card: moves, name: shows }, 0.5, { stays: true });
        const next = laidAt(SLOT, PLACE);
        playPartsAt(SLOT, { card: moves, name: shows }, 0.5);

        end();

        for (const part of [next.card, next.name]) expect(part.playing).toHaveLength(1);
    });
});

describe("a play that adds", () => {
    const shakes = (): Pose => ({ ...POSE, x: 0, y: 3 });

    it("leaves another play on the same place playing, and each adds to what plays there", () => {
        const table = drawnAt(PLACE);
        mark(table, TABLE);

        playAt(TABLE, shakes, 0.2, { composite: "add" });
        playAt(TABLE, shakes, 0.2, { composite: "add", startsAfter: 0.1 });

        expect(table.playing.map(({ adds }) => adds)).toEqual([true, true]);
    });
});

describe("how a play ends", () => {
    const shakes = (): Pose => ({ ...POSE, x: 0, y: 3 });
    const COMPOSITED = [
        { played: "one that takes its place's motion over", composite: "replace" },
        { played: "one that adds to it", composite: "add" },
    ] as const;

    it.each(COMPOSITED)("is the animation it started alone where it ends alone: $played", ({ composite }) => {
        const table = drawnAt(PLACE);
        const laid = laidAt(SLOT, PLACE);
        table.append(laid.card);
        mark(table, TABLE);
        playPartsAt(SLOT, { card: moves }, 0.5);
        const other = playAt(TABLE, shakes, 0.2, { composite, endsAlone: true });
        const first = table.playing[0];

        const end = playAt(TABLE, shakes, 0.2, { composite, endsAlone: true });
        end();

        expect(table.playing).toEqual([first]);
        expect(laid.card.playing).toHaveLength(1);
        other();
        expect(table.playing).toEqual([]);
        expect(laid.card.playing).toHaveLength(1);
    });

    it.each(COMPOSITED)("is everything on the place and inside it unless it ends alone: $played", ({ composite }) => {
        const table = drawnAt(PLACE);
        const laid = laidAt(SLOT, PLACE);
        table.append(laid.card);
        mark(table, TABLE);
        playPartsAt(SLOT, { card: moves }, 0.5);

        const end = playAt(TABLE, shakes, 0.2, { composite });
        end();

        expect(table.playing).toEqual([]);
        expect(laid.card.playing).toEqual([]);
    });
});

describe("endings that let places rest", () => {
    // What the drawn things are asked and told to cancel, in the order it happens.
    function callsOn(...drawn: readonly Drawn[]): string[] {
        const calls: string[] = [];
        for (const element of drawn) {
            const ask = element.getAnimations.bind(element);
            element.getAnimations = (options) => {
                calls.push("asked");
                return ask(options).map(
                    (animation) =>
                        ({
                            cancel: () => {
                                calls.push("cancelled");
                                animation.cancel();
                            },
                        }) as Animation,
                );
            };
        }
        return calls;
    }

    const held = (anchor: Anchor, tracks: Parameters<typeof playPartsAt>[1]): Ending =>
        playPartsAt(anchor, tracks, 0.5, { stays: true });

    it("ask every part of one ending before the first play is cancelled", () => {
        const laid = laidAt(SLOT, PLACE);
        const end = held(SLOT, { card: moves, name: shows });
        const calls = callsOn(laid.card, laid.name);

        end();

        expect(calls).toEqual(["asked", "asked", "cancelled", "cancelled"]);
    });

    it.each([
        {
            made: "made one",
            end: (endings: Ending[]) => {
                together(endings)();
            },
        },
        { made: "let rest as a list", end: rest },
    ])("ask every place of several endings before the first play is cancelled or wait called off: $made", ({ end }) => {
        const slot = laidAt(SLOT, PLACE);
        const top = laidAt(TOP, PLACE);
        const endings = [held(SLOT, { card: moves }), held(TOP, { card: moves })];
        const calls = callsOn(slot.card, top.card);

        end([
            ...endings,
            () => {
                calls.push("called off");
            },
        ]);

        expect(calls).toEqual(["asked", "asked", "cancelled", "cancelled", "called off"]);
        expect([...slot.card.playing, ...top.card.playing]).toEqual([]);
    });

    it("are gone from a list once it is let rest", () => {
        laidAt(SLOT, PLACE);
        const playing = [held(SLOT, { card: moves })];

        rest(playing);

        expect(playing).toEqual([]);
    });
});

describe("a jolt played at its place", () => {
    const CHAIR: Anchor = { role: "chair", seat: 1 };
    const hops = (): Pose => ({ ...POSE, x: 0, y: -3 });

    it.each([
        { name: "what a look marked for its place", part: undefined, shaken: "rests" },
        { name: "the part named at its place", part: "coaster", shaken: "coaster" },
    ] as const)("plays on $name alone, from its first strike on and added to what moves it", ({ part, shaken }) => {
        const laid = laidAt(CHAIR, PLACE);

        shakeAt(CHAIR, { on: "seat", track: hops, startsAfter: 0.25, seconds: 0.75 }, { part });

        expect(playingOn(laid)).toEqual(laid[shaken].playing);
        expect(laid[shaken].playing).toMatchObject([{ adds: true, milliseconds: 500 }]);
    });

    it("tells its ending once it has played out, and not before", () => {
        const laid = laidAt(CHAIR, PLACE);
        const over = vi.fn();

        const end = shakeAt(CHAIR, { on: "seat", track: hops, startsAfter: 0, seconds: 0.5 }, { over });
        const told = over.mock.calls.length;
        playOut(laid.rests);

        expect(told).toBe(0);
        expect(over).toHaveBeenCalledExactlyOnceWith(end);
    });
});

describe("what is marked at an anchor", () => {
    it("is one thing while its element stays, another for another element and nothing while unmarked", () => {
        const unmark = mark(drawnAt(PLACE), SLOT);
        const first = markedAt(SLOT);

        expect(markedAt(SLOT)).toBe(first);
        unmark();
        expect(markedAt(SLOT)).toBeUndefined();
        mark(drawnAt(PLACE), SLOT);
        expect(markedAt(SLOT)).not.toBe(first);
    });

    it("is told apart for each part of an anchor", () => {
        mark(drawnAt(PLACE), SLOT);
        mark(drawnAt(PLACE), SLOT, "shade");

        expect(markedAt(SLOT, "shade")).toBe(markedAt(SLOT, "shade"));
        expect(markedAt(SLOT, "shade")).not.toBe(markedAt(SLOT));
        expect(markedAt(SLOT, "card")).toBeUndefined();
    });
});
