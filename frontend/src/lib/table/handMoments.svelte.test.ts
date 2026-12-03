// @vitest-environment jsdom
import { flushSync } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MOTION_SETS, type MotionSet } from "#lib/motionSets.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";
import { drawnAt, laidAt, mark, playingOn, startOf, startsOff, takeAllAway, type Drawn } from "./anchors.fixtures.ts";
import { handMoments } from "./handMoments.svelte.ts";
import type { HeldCards } from "./heldPlaces.svelte.ts";

const [LEFT, RIGHT] = [1, 2];
const SEVEN: Card = { suit: "karo", rank: "seven" };
const ACE: Card = { suit: "karo", rank: "ace" };
const TEN: Card = { suit: "herz", rank: "ten" };
const KING: Card = { suit: "pik", rank: "king" };

const SKAT: Place[] = [
    { x: 180, y: 370, width: 46, turn: 0 },
    { x: 205, y: 373, width: 46, turn: 0 },
];
const IN_THE_HAND: Place[] = [
    { x: 100, y: 790, width: 74, turn: 0 },
    { x: 150, y: 790, width: 74, turn: 0 },
    { x: 200, y: 790, width: 74, turn: 0 },
    { x: 250, y: 790, width: 74, turn: 0 },
];
const IN_THE_FAN: Place[] = [
    { x: 250, y: 120, width: 21, turn: 0 },
    { x: 259, y: 120, width: 21, turn: 0 },
];
const FAN_LEAVES: Place = { x: 60, y: 120, width: 21, turn: 0 };

const MOVING: MotionSet = MOTION_SETS.verspielt;
const GAME = "a game";

interface Page extends HeldCards {
    readonly hidden: ReadonlyMap<number, number>;
}
const page = (about: Partial<Page> = {}): Page => ({
    game: GAME,
    own: [],
    open: [],
    skat: 0,
    hidden: new Map(),
    ...about,
});

type Pieces = ReturnType<typeof laidAt>;
const held = (card: Card, place: Place): Pieces => laidAt({ role: "held", card }, place);
const skatCard = (index: number): Pieces => laidAt({ role: "skat", index }, SKAT[index] as Place);
const backOf = (seat: number, index: number, place: Place): Pieces => laidAt({ role: "back", seat, index }, place);

// The share of its whole width a played piece starts at: edge-on is close to none of it.
function startsAsWideAs(piece: Drawn): number {
    const [wide, tall] = startOf(piece).slice(3, 5) as [number, number];
    return wide / tall;
}
const off = (from: Place, to: Place): number[] => [from.x - to.x, from.y - to.y];

describe("the hands' moments", () => {
    let drawn = $state.raw<Page>(page());
    let motion = $state.raw<MotionSet | undefined>(MOVING);
    // Where the held cards and the skat's stood before the latest drawing, as the memory answers it.
    let stood: [Card, Place][] = [];
    let lay: Place[] = [];
    let stop: (() => void) | undefined;

    function start(): void {
        stop = $effect.root(() => {
            handMoments({
                held: () => drawn,
                hidden: () => drawn.hidden,
                placesBefore: {
                    held: (card) => stood.find(([each]) => each === card)?.[1],
                    skat: (index) => lay[index],
                },
                motion: () => motion,
            });
        });
        flushSync();
    }

    // A table arrives that the page draws as `next`.
    function arrives(next: Page): void {
        drawn = next;
        flushSync();
    }

    beforeEach(() => {
        drawn = page();
        motion = MOVING;
        [stood, lay] = [[], []];
    });

    afterEach(() => {
        stop?.();
        takeAllAway();
    });

    // The viewer holds the seven and the ace, the skat lies on the felt, and the page shows it all at rest.
    function holdingTwoBesideTheSkat(): Pieces[] {
        const hand = [held(SEVEN, IN_THE_HAND[0] as Place), held(ACE, IN_THE_HAND[3] as Place)];
        arrives(page({ own: [SEVEN, ACE], skat: 2 }));
        start();
        return hand;
    }

    describe("as the viewer takes the skat", () => {
        it("carry each new card from its skat card's place, back first, and nothing else", () => {
            const [seven, ace] = holdingTwoBesideTheSkat();
            const [ten, king] = [held(TEN, IN_THE_HAND[1] as Place), held(KING, IN_THE_HAND[2] as Place)];
            [stood, lay] = [
                [
                    [SEVEN, IN_THE_HAND[0] as Place],
                    [ACE, IN_THE_HAND[3] as Place],
                ],
                SKAT,
            ];

            arrives(page({ own: [SEVEN, TEN, KING, ACE] }));

            expect(startsOff(ten.card)).toEqual(off(SKAT[0] as Place, IN_THE_HAND[1] as Place));
            expect(startsOff(king.card)).toEqual(off(SKAT[1] as Place, IN_THE_HAND[2] as Place));
            expect(ten.rear.playing[0]?.frames[0]?.opacity).toBe(1);
            expect(ten.rear.playing[0]?.frames.at(-1)?.opacity).toBe(0);
            expect(playingOn(seven as Pieces, ace as Pieces)).toEqual([]);
            expect([ten.rests.playing, king.rests.playing]).toEqual([[], []]);
        });

        it("carry a card once the look has marked it, whichever comes first", () => {
            holdingTwoBesideTheSkat();
            [stood, lay] = [
                [
                    [SEVEN, IN_THE_HAND[0] as Place],
                    [ACE, IN_THE_HAND[3] as Place],
                ],
                SKAT,
            ];
            arrives(page({ own: [SEVEN, TEN, ACE] }));

            const ten = held(TEN, IN_THE_HAND[1] as Place);
            flushSync();
            arrives(page({ own: [SEVEN, TEN, ACE] }));

            expect(ten.card.playing).toHaveLength(1);
        });

        it("leave a new card at rest whose skat card no look had marked", () => {
            holdingTwoBesideTheSkat();
            const ten = held(TEN, IN_THE_HAND[1] as Place);

            arrives(page({ own: [SEVEN, TEN, ACE] }));

            expect(playingOn(ten)).toEqual([]);
        });
    });

    describe("as another seat takes the skat", () => {
        it("carry its two newest backs from the skat's places as backs", () => {
            const older = backOf(RIGHT, 9, IN_THE_FAN[0] as Place);
            arrives(
                page({
                    skat: 2,
                    hidden: new Map([
                        [LEFT, 10],
                        [RIGHT, 10],
                    ]),
                }),
            );
            start();
            const newest = [backOf(RIGHT, 10, IN_THE_FAN[0] as Place), backOf(RIGHT, 11, IN_THE_FAN[1] as Place)];
            lay = SKAT;

            arrives(
                page({
                    hidden: new Map([
                        [LEFT, 10],
                        [RIGHT, 12],
                    ]),
                }),
            );

            expect(newest.map(({ card }) => startsOff(card))).toEqual([
                off(SKAT[0] as Place, IN_THE_FAN[0] as Place),
                off(SKAT[1] as Place, IN_THE_FAN[1] as Place),
            ]);
            expect(newest.map(({ card }) => startsAsWideAs(card))).toEqual([1, 1]);
            expect(playingOn(older)).toEqual([]);
        });
    });

    describe("as the skat is put back", () => {
        it("carry each skat card from where a card that left the viewer's hand stood, opening from edge-on", () => {
            const hand = [held(SEVEN, IN_THE_HAND[0] as Place), held(ACE, IN_THE_HAND[1] as Place)];
            arrives(page({ own: [SEVEN, TEN, KING, ACE] }));
            start();
            const skat = [skatCard(0), skatCard(1)];
            stood = [
                [SEVEN, IN_THE_HAND[0] as Place],
                [TEN, IN_THE_HAND[1] as Place],
                [KING, IN_THE_HAND[2] as Place],
                [ACE, IN_THE_HAND[3] as Place],
            ];

            arrives(page({ own: [SEVEN, ACE], skat: 2 }));

            expect(skat.map(({ card }) => startsOff(card))).toEqual([
                off(IN_THE_HAND[1] as Place, SKAT[0] as Place),
                off(IN_THE_HAND[2] as Place, SKAT[1] as Place),
            ]);
            for (const { card } of skat) expect(startsAsWideAs(card)).toBeLessThan(0.1);
            expect(hand[0]?.rests.playing).toEqual([]);
            expect(hand[1]?.rests.playing).toHaveLength(1);
        });

        it("carry each skat card as a back from the fan of the seat that holds fewer", () => {
            mark(drawnAt(FAN_LEAVES), { role: "backs", seat: LEFT });
            arrives(
                page({
                    hidden: new Map([
                        [LEFT, 12],
                        [RIGHT, 10],
                    ]),
                }),
            );
            start();
            const skat = [skatCard(0), skatCard(1)];

            arrives(
                page({
                    skat: 2,
                    hidden: new Map([
                        [LEFT, 10],
                        [RIGHT, 10],
                    ]),
                }),
            );

            expect(startsOff((skat[0] as Pieces).card)).toEqual(off(FAN_LEAVES, SKAT[0] as Place));
            expect(skat.map(({ card }) => startsAsWideAs(card))).toEqual([1, 1]);
        });

        it("leave the skat at rest when no hand the page draws gave it", () => {
            arrives(page({ hidden: new Map([[LEFT, 10]]) }));
            start();
            const skat = [skatCard(0), skatCard(1)];

            arrives(
                page({
                    skat: 2,
                    hidden: new Map([
                        [LEFT, 10],
                        [RIGHT, 10],
                    ]),
                }),
            );

            expect(playingOn(...skat)).toEqual([]);
        });
    });

    describe("as a hand changes", () => {
        it("slide every card that moved from where it stood, and none that stayed or left", () => {
            const [seven, ace] = [held(SEVEN, IN_THE_HAND[0] as Place), held(ACE, IN_THE_HAND[1] as Place)];
            const open = held(KING, IN_THE_FAN[0] as Place);
            arrives(page({ own: [SEVEN, TEN, ACE], open: [TEN, KING] }));
            start();
            stood = [
                [SEVEN, IN_THE_HAND[0] as Place],
                [TEN, IN_THE_HAND[1] as Place],
                [ACE, IN_THE_HAND[2] as Place],
                [KING, IN_THE_FAN[1] as Place],
            ];

            arrives(page({ own: [SEVEN, ACE], open: [KING] }));

            expect(startsOff(ace.rests)).toEqual(off(IN_THE_HAND[2] as Place, IN_THE_HAND[1] as Place));
            expect(startsOff(open.rests)).toEqual(off(IN_THE_FAN[1] as Place, IN_THE_FAN[0] as Place));
            expect(seven.rests.playing).toEqual([]);
            expect(playingOn(seven, ace, open)).toHaveLength(2);
        });

        it("play nothing anew on a hand that slid once another chair's hidden cards change alone", () => {
            const [seven, ace] = [held(SEVEN, IN_THE_HAND[0] as Place), held(ACE, IN_THE_HAND[1] as Place)];
            arrives(page({ own: [SEVEN, TEN, ACE], hidden: new Map([[LEFT, 10]]) }));
            start();
            // The memory measures as the held cards change, so it answers these places until they change again.
            stood = [
                [SEVEN, IN_THE_HAND[0] as Place],
                [TEN, IN_THE_HAND[1] as Place],
                [ACE, IN_THE_HAND[2] as Place],
            ];
            arrives(page({ own: [SEVEN, ACE], hidden: new Map([[LEFT, 10]]) }));
            const [slide] = ace.rests.playing;

            arrives(page({ own: [SEVEN, ACE], hidden: new Map([[LEFT, 9]]) }));

            expect(playingOn(seven, ace)).toHaveLength(1);
            expect(ace.rests.playing[0]).toBe(slide);
        });

        it("slide a card that still slides from where it is drawn then, and end the slide before it", () => {
            const [seven, ace] = [held(SEVEN, IN_THE_HAND[1] as Place), held(ACE, IN_THE_HAND[0] as Place)];
            arrives(page({ own: [SEVEN, ACE] }));
            start();
            stood = [
                [SEVEN, IN_THE_HAND[0] as Place],
                [ACE, IN_THE_HAND[1] as Place],
            ];
            arrives(page({ own: [ACE, SEVEN] }));
            stood = [
                [ACE, IN_THE_HAND[2] as Place],
                [SEVEN, IN_THE_HAND[3] as Place],
            ];

            arrives(page({ own: [SEVEN, ACE] }));

            expect(seven.rests.playing).toHaveLength(1);
            expect(startsOff(seven.rests)).toEqual(off(IN_THE_HAND[3] as Place, IN_THE_HAND[1] as Place));
            expect(startsOff(ace.rests)).toEqual(off(IN_THE_HAND[2] as Place, IN_THE_HAND[0] as Place));
        });
    });

    describe("on a page that shows every card at rest", () => {
        // The viewer's hand changes its order and takes the skat in one drawing.
        function changes(about: Partial<Page> = {}): Pieces[] {
            const pieces = [held(SEVEN, IN_THE_HAND[1] as Place), held(TEN, IN_THE_HAND[0] as Place)];
            [stood, lay] = [[[SEVEN, IN_THE_HAND[0] as Place]], SKAT];
            arrives(page({ own: [TEN, SEVEN], ...about }));
            return pieces;
        }

        it("play nothing on the first drawing, as after a reload or a look switched on", () => {
            const pieces = changes();
            start();

            expect(playingOn(...pieces)).toEqual([]);
        });

        it.each([
            { why: "the stage does not move", stage: undefined, before: GAME, now: GAME },
            { why: "another game is dealt", stage: MOVING, before: GAME, now: "the game after it" },
            { why: "no hand runs", stage: MOVING, before: null, now: null },
        ])("play nothing while $why", ({ stage, before, now }) => {
            motion = stage;
            arrives(page({ game: before, own: [SEVEN], skat: 2 }));
            start();

            expect(playingOn(...changes({ game: now }))).toEqual([]);
        });

        it("let rest what plays once the stage stops moving, and play nothing of it afterwards", () => {
            arrives(page({ own: [SEVEN], skat: 2 }));
            start();
            const pieces = changes();
            expect(playingOn(...pieces)).not.toEqual([]);

            motion = undefined;
            flushSync();
            motion = MOVING;
            flushSync();

            expect(playingOn(...pieces)).toEqual([]);
        });

        it("let rest what a game carried once the next is dealt", () => {
            arrives(page({ own: [SEVEN], skat: 2 }));
            start();
            const pieces = changes();

            arrives(page({ game: "the game after it", own: [TEN, SEVEN], skat: 2 }));

            expect(playingOn(...pieces)).toEqual([]);
        });
    });
});
