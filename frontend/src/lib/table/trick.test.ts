import { describe, expect, it } from "vitest";
import { declaringAt, FOREHAND, MIDDLEHAND, playing, REARHAND, table } from "#lib/cues.fixtures.ts";
import { SETTLED, type StageState } from "#lib/stage.ts";
import { words } from "#lib/words.ts";
import {
    cardName,
    type Card,
    type Declaring,
    type Hand,
    type LastTrick,
    type Playing,
    type Table,
} from "../../routes/(start)/tables.ts";
import { lastTrickScene, NO_TRICK_INPUT, trickScene } from "./trick.ts";

const KARO_SEVEN: Card = { suit: "karo", rank: "seven" };
const KARO_ACE: Card = { suit: "karo", rank: "ace" };
const HERZ_TEN: Card = { suit: "herz", rank: "ten" };
// Played in turn from the forehand, so the middlehand takes it.
const FINISHED: LastTrick = {
    cards: [KARO_SEVEN, KARO_ACE, HERZ_TEN],
    leader_seat: FOREHAND,
    taker_seat: MIDDLEHAND,
};
const GLIDING: StageState = { ...SETTLED, phase: "gliding", trick: FINISHED, until: 1 };

function declaring(game: "grand" | "null" | "kreuz"): Declaring {
    return {
        ...declaringAt("declared"),
        declaration: { game, hand: false, ouvert: false, announcement: "none" },
    };
}

// A declared game in play with the viewer in `mine`'s chair, none for a watcher; `changes` are the play's state.
function gameAt(mine: number | null, changes: Partial<Playing>, game: Declaring = declaring("kreuz")): Table {
    const dealt = table(1, [10, 10, 10], { declaring: game, current: [] });
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === mine })),
        hand: { ...(dealt.hand as Hand), playing: playing(changes) },
    };
}

function ramschAt(changes: Partial<Playing>): Table {
    const dealt = gameAt(null, changes);
    return { ...dealt, hand: { ...(dealt.hand as Hand), ramsch: true, declaring: null } };
}

describe("trickScene", () => {
    it("is none while no game or Ramsch is played", () => {
        const waiting = gameAt(null, {});

        expect(trickScene({ ...waiting, hand: null }, NO_TRICK_INPUT)).toBeNull();
        expect(
            trickScene({ ...waiting, hand: { ...(waiting.hand as Hand), playing: null } }, NO_TRICK_INPUT),
        ).toBeNull();
    });

    it("lays each card of the trick under its player's name, with the viewer's own as „Du“", () => {
        const scene = trickScene(
            gameAt(MIDDLEHAND, {
                current_trick: [
                    { seat: FOREHAND, card: KARO_SEVEN },
                    { seat: MIDDLEHAND, card: KARO_ACE },
                ],
            }),
            NO_TRICK_INPUT,
        );

        expect(scene?.name).toBe(words["play.trick"]);
        expect(scene?.cards.map(({ card, name, face }) => [card, name, face])).toEqual([
            [KARO_SEVEN, "player 1", cardName(KARO_SEVEN)],
            [KARO_ACE, words["play.sideYou"], cardName(KARO_ACE)],
        ]);
    });

    it.each([
        { game: "kreuz", sign: "kreuz" },
        { game: "grand", sign: "grand" },
        { game: "null", sign: "null" },
    ] as const)("carries the sign of a $game game, whatever its kind", ({ game, sign }) => {
        expect(trickScene(gameAt(null, {}, declaring(game)), NO_TRICK_INPUT)?.sign).toBe(sign);
    });

    it("carries no sign in a Ramsch, whose trick lies in the middle like any game's", () => {
        const scene = trickScene(ramschAt({ current_trick: [{ seat: REARHAND, card: HERZ_TEN }] }), NO_TRICK_INPUT);

        expect(scene?.sign).toBeNull();
        expect(scene?.cards.map(({ card }) => card)).toEqual([HERZ_TEN]);
    });

    it.each([
        { viewer: MIDDLEHAND, says: words["play.trickForYou"], case: "the viewer took the trick" },
        { viewer: FOREHAND, says: null, case: "another seat took the trick" },
        { viewer: null, says: null, case: "the viewer only watches" },
    ])("says „Stich für dich“ only when $case, while it lies on the felt", ({ viewer, says }) => {
        const lying = gameAt(viewer, { current_trick: [], last_trick: FINISHED });

        expect(trickScene(lying, { stage: SETTLED, mode: "stay" })?.forYou).toBe(says);
    });

    it("says nothing of a trick that no longer lies on the felt", () => {
        const swept = gameAt(MIDDLEHAND, { current_trick: [], last_trick: FINISHED });

        expect(trickScene(swept, { stage: SETTLED, mode: "sweep" })?.forYou).toBeNull();
    });

    it("counts each seat's taken tricks in its pile and rims the one that holds the last trick", () => {
        const taken = [
            { seat: FOREHAND, tricks: 1 },
            { seat: MIDDLEHAND, tricks: 2 },
            { seat: REARHAND, tricks: 0 },
        ];

        const scene = trickScene(gameAt(null, { taken, last_trick: FINISHED }), NO_TRICK_INPUT);

        expect([FOREHAND, MIDDLEHAND, REARHAND].map((seat) => scene?.piles.get(seat))).toEqual([
            { tricks: 1, rimmed: false, landing: false },
            { tricks: 2, rimmed: true, landing: false },
            { tricks: 0, rimmed: false, landing: false },
        ]);
    });

    it("lands the finished trick on its taker's pile while the stage glides it there", () => {
        const taken = [
            { seat: FOREHAND, tricks: 0 },
            { seat: MIDDLEHAND, tricks: 1 },
            { seat: REARHAND, tricks: 0 },
        ];

        const scene = trickScene(gameAt(null, { taken, last_trick: FINISHED }), { stage: GLIDING, mode: "sweep" });

        expect(scene?.piles.get(MIDDLEHAND)).toEqual({ tricks: 1, rimmed: true, landing: true });
    });
});

describe("lastTrickScene", () => {
    it("holds the last trick in its taker's pile with the cards in play order and shows it once asked", () => {
        const swept = gameAt(null, { current_trick: [], last_trick: FINISHED });

        const scene = lastTrickScene(swept, { stage: SETTLED, mode: "sweep", looking: true });

        expect(scene.shown).toBe(true);
        expect(scene.trick?.takerSeat).toBe(MIDDLEHAND);
        expect(scene.trick?.taker).toBe(scene.trick?.cards.find(({ seat }) => seat === MIDDLEHAND)?.name);
        expect(scene.trick?.cards.map(({ card, face }) => [card, face])).toEqual([
            [KARO_SEVEN, cardName(KARO_SEVEN)],
            [KARO_ACE, cardName(KARO_ACE)],
            [HERZ_TEN, cardName(HERZ_TEN)],
        ]);
    });

    it("keeps the trick back but not shown until the person asks", () => {
        const swept = gameAt(null, { current_trick: [], last_trick: FINISHED });

        expect(lastTrickScene(swept, { stage: SETTLED, mode: "sweep", looking: false })).toMatchObject({
            shown: false,
            trick: { takerSeat: MIDDLEHAND },
        });
    });

    it("holds no trick and shows none, however much is asked, while no trick was taken", () => {
        expect(lastTrickScene(gameAt(null, {}), { ...NO_TRICK_INPUT, looking: true })).toMatchObject({
            trick: null,
            shown: false,
        });
    });
});
