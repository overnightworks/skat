import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BidRun } from "#lib/bidRun.ts";
import type { Cue } from "#lib/cues.ts";
import { MOTION_SETS } from "#lib/motionSets.ts";
import { timingOf, type Timing } from "#lib/stage.ts";
import { BID_EIGHTEEN, OWN_SEAT, soundAt, tableSeenFrom } from "#lib/tableSound.fixtures.ts";
import { runPace } from "#lib/takt/bids.ts";
import { dealSeconds, stepsEndAfter } from "#lib/takt/deal.ts";
import { FakePort } from "../testing/fakePort.ts";
import { stubBrowser } from "../testing/stubBrowser.ts";
import type { LastTrick, Playing, Table } from "../routes/(start)/tables.ts";

const TAKER_SEAT = 3;
const LOOKED_AT_SEAT = 2;
const TRICK: LastTrick = {
    cards: [
        { suit: "kreuz", rank: "king" },
        { suit: "herz", rank: "nine" },
        { suit: "kreuz", rank: "ace" },
    ],
    leader_seat: 1,
    taker_seat: TAKER_SEAT,
};
const TAKEN: Cue = { kind: "trick-taken", trick: TRICK };
const CARD_PLAYED: Cue = { kind: "card-played", seat: TAKER_SEAT, card: { suit: "kreuz", rank: "ace" } };
const AUCTION_ENDED: Cue = { kind: "auction-ended" };
const TURN: Cue = { kind: "turn-came" };
const DEALT: Cue = { kind: "dealt" };
// Each page plays the leise set, whose turn is two voices and whose sweep is one.
const SOUND_SET = { soundSet: "leise" };
const TURN_VOICES = 2;
const SWEEP_VOICES = 1;
const PLAYING = { turn_seat: TAKER_SEAT } as Playing;
const TABLE_IN_PLAY = { hand: { playing: PLAYING } } as unknown as Table;
const TABLE_BETWEEN_HANDS = { hand: null } as unknown as Table;
const TIMING = timingOf(MOTION_SETS.verspielt, false) as Timing;
// From a trick's last card until the card that took it lifts, until the trick is gathered, how much longer the last
// trick of a hand stands lifted, and the trick's way to its pile; a timer ends on a whole millisecond.
const LIES_MILLISECONDS = Math.ceil(TIMING.liesMilliseconds);
const REST_MILLISECONDS = Math.ceil(TIMING.liesMilliseconds + TIMING.liftedMilliseconds);
const LAST_HOLD_MILLISECONDS = Math.ceil(TIMING.lastHoldMilliseconds);
const GLIDE_MILLISECONDS = Math.ceil(TIMING.glideMilliseconds);

// The stage is module state, so each test reads a module of its own, on a page whose player stored `stored`.
// `sweeps` counts the voices the page's sound started for sweeps since the first tap woke it; a page not yet tapped sounds nothing.
async function stageOnAPage(
    stored: Record<string, unknown>,
    options: { hidden?: boolean; tapped?: boolean; vibrate?: (pattern: readonly number[]) => void } = {},
) {
    vi.resetModules();
    const { started, listeners } = stubBrowser({
        reducedMotion: true,
        stored: JSON.stringify({ ...SOUND_SET, ...stored }),
        hidden: options.hidden,
        vibrate: options.vibrate,
    });
    const { loadSettings } = await import("#lib/settings.svelte.ts");
    loadSettings();
    const { armSound } = await import("#lib/tableSound.ts");
    armSound();
    if (options.tapped !== false) {
        listeners.get("pointerup")?.();
        // Waking the device plays one silent sample, which the stand-in counts as a start.
        await vi.waitFor(() => {
            expect(started.length).toBeGreaterThan(0);
        });
    }
    const awake = started.length;
    const stage = await import("#lib/stage.svelte.ts");
    return { stage, sweeps: () => started.length - awake, voicesStarted: () => started.length };
}

// A device that asks for reduced motion moves the table only when the player overrides it.
const MOVING = { replayMotion: true };

beforeEach(() => {
    vi.useFakeTimers();
});

afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

describe("a finished trick on the page's stage", () => {
    it("rests, then glides to its taker's pile with the sweep sound, then settles", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        expect(stage.trickIsMoving()).toBe(true);
        expect(stage.currentStage().trick).toEqual(TRICK);
        expect(stage.currentStage().before).toBe(PLAYING);
        expect(stage.sweepingTo()).toBeNull();
        expect(sweeps()).toBe(0);

        vi.advanceTimersByTime(REST_MILLISECONDS);

        expect(stage.sweepingTo()).toBe(TAKER_SEAT);
        const swept = sweeps();
        expect(swept).toBeGreaterThan(0);

        vi.advanceTimersByTime(GLIDE_MILLISECONDS);

        expect(stage.trickIsMoving()).toBe(false);
        expect(stage.sweepingTo()).toBeNull();
        expect(sweeps()).toBe(swept);
    });

    it("sounds no sweep before the first tap has woken the page's sound", async () => {
        const { stage, voicesStarted } = await stageOnAPage(MOVING, { tapped: false });

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);
        vi.advanceTimersByTime(REST_MILLISECONDS + GLIDE_MILLISECONDS);

        expect(stage.trickIsMoving()).toBe(false);
        expect(voicesStarted()).toBe(0);
    });

    it("shows at once and still sounds the sweep when the device asks for reduced motion", async () => {
        const { stage, sweeps } = await stageOnAPage({});

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        expect(stage.trickIsMoving()).toBe(false);
        expect(sweeps()).toBeGreaterThan(0);
    });

    it("shows at once and sounds no sweep while the window is hidden", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING, { hidden: true });

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        expect(stage.trickIsMoving()).toBe(false);
        expect(sweeps()).toBe(0);
    });

    it("keeps no playing before it when the table before was between hands", async () => {
        const { stage } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CARD_PLAYED, TAKEN]);

        expect(stage.currentStage().before).toBeNull();
    });

    it("lies on the felt with no stage under „liegen lassen“ when no lead follows", async () => {
        const { stage, sweeps } = await stageOnAPage({ ...MOVING, lastTrick: "stay" });

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        expect(stage.trickIsMoving()).toBe(false);
        expect(sweeps()).toBe(0);
    });

    it("settles at once when the window jumps, sounds the sweep it had not yet heard and ends the wait", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        stage.jumpStage();
        vi.advanceTimersByTime(REST_MILLISECONDS + GLIDE_MILLISECONDS);

        expect(stage.trickIsMoving()).toBe(false);
        expect(sweeps()).toBeGreaterThan(0);
    });

    it("settles at once when the window turns hidden, and no more once the hook has ended", async () => {
        const { stage } = await stageOnAPage(MOVING);
        const listeners = new Map<string, () => void>();
        Object.assign(document, {
            addEventListener: (type: string, handler: () => void) => listeners.set(type, handler),
            removeEventListener: (type: string) => listeners.delete(type),
        });
        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);
        const end = stage.jumpStageWhenHidden();

        listeners.get("visibilitychange")?.();
        expect(stage.trickIsMoving()).toBe(true);
        Object.assign(document, { hidden: true });
        listeners.get("visibilitychange")?.();
        expect(stage.trickIsMoving()).toBe(false);

        end();
        expect(listeners.has("visibilitychange")).toBe(false);
    });

    it("settles at once with the first table of a page and ends the wait", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        stage.receiveOnStage(undefined, []);
        vi.advanceTimersByTime(REST_MILLISECONDS + GLIDE_MILLISECONDS);

        expect(stage.trickIsMoving()).toBe(false);
        expect(sweeps()).toBe(0);
    });

    it("settles at once when the page resets, so a table left behind sounds nothing", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);

        stage.resetStage();
        vi.advanceTimersByTime(REST_MILLISECONDS + GLIDE_MILLISECONDS);

        expect(stage.trickIsMoving()).toBe(false);
        expect(sweeps()).toBe(0);
    });
});

const SITTER = { seat: TAKER_SEAT, name: "Nova", agent: true, mine: false };
const CHAIR_TAKEN: Cue = { kind: "chair-taken", inHand: false, ...SITTER };
const CHAIR_STOOD: Cue = { kind: "chair-stood", ...SITTER };
const OTHER_SEAT = 1;
const SIT_MILLISECONDS = MOTION_SETS.verspielt.chairSitsSeconds * 1000;
const EMPTY_MILLISECONDS = MOTION_SETS.verspielt.chairEmptiesSeconds * 1000;

describe("the card that took a trick on the page's stage", () => {
    it("is named once the trick has lain, while it lifts and while the trick glides, and carries no seal", async () => {
        const { stage } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN]);
        expect(stage.takingCard()).toBeNull();

        vi.advanceTimersByTime(LIES_MILLISECONDS);
        expect(stage.takingCard()).toEqual({ seat: TAKER_SEAT, seal: null });
        expect(stage.sweepingTo()).toBeNull();

        vi.advanceTimersByTime(REST_MILLISECONDS - LIES_MILLISECONDS);
        expect(stage.takingCard()).toEqual({ seat: TAKER_SEAT, seal: null });
        expect(stage.sweepingTo()).toBe(TAKER_SEAT);

        vi.advanceTimersByTime(GLIDE_MILLISECONDS);
        expect(stage.takingCard()).toBeNull();
    });

    it.each([
        { name: "the seal of a game won", declarerWon: true, seal: "won" },
        { name: "the seal of a game lost", declarerWon: false, seal: "lost" },
        { name: "no seal in a Ramsch", declarerWon: null, seal: null },
    ])("carries $name when its trick closes the hand", async ({ declarerWon, seal }) => {
        const { stage } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN], { declarerWon, whenResultShown: vi.fn() });
        expect(stage.takingCard()).toBeNull();

        vi.advanceTimersByTime(LIES_MILLISECONDS);

        expect(stage.takingCard()).toEqual({ seat: TAKER_SEAT, seal });
    });
});

describe("the result of the hand the last trick closes on the page's stage", () => {
    it("is shown once the last trick has rested, lifted its taking card and swept, and not before", async () => {
        const { stage } = await stageOnAPage(MOVING);
        const showResult = vi.fn();

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN], { declarerWon: true, whenResultShown: showResult });
        vi.advanceTimersByTime(REST_MILLISECONDS + LAST_HOLD_MILLISECONDS - 1);
        expect(showResult).not.toHaveBeenCalled();

        vi.advanceTimersByTime(GLIDE_MILLISECONDS);

        expect(showResult).toHaveBeenCalledTimes(1);
    });

    it("is shown at once when the device asks for reduced motion", async () => {
        const { stage } = await stageOnAPage({});
        const showResult = vi.fn();

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN], { declarerWon: true, whenResultShown: showResult });

        expect(showResult).toHaveBeenCalledTimes(1);
    });

    it("is shown when the window turns hidden while the last trick rests", async () => {
        const { stage } = await stageOnAPage(MOVING);
        const showResult = vi.fn();

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN], { declarerWon: true, whenResultShown: showResult });
        stage.jumpStage();

        expect(showResult).toHaveBeenCalledTimes(1);
    });

    it("moves only on a page whose stage has a budget", async () => {
        expect((await stageOnAPage(MOVING)).stage.stageMoves()).toBe(true);
        expect((await stageOnAPage({})).stage.stageMoves()).toBe(false);
        expect((await stageOnAPage(MOVING, { hidden: true })).stage.stageMoves()).toBe(false);
    });

    it("plays a moment in the player's set, and in none while it does not move", async () => {
        const dezent = { ...MOVING, motionSet: MOTION_SETS.dezent.id };

        expect((await stageOnAPage(dezent)).stage.motionOnStage()).toEqual(MOTION_SETS.dezent);
        expect((await stageOnAPage({ motionSet: MOTION_SETS.dezent.id })).stage.motionOnStage()).toBeUndefined();
        expect((await stageOnAPage(dezent, { hidden: true })).stage.motionOnStage()).toBeUndefined();
    });
});

describe("a chair that changes hands on the page's stage", () => {
    it("moves from the update until the set's time is over, and no other chair moves", async () => {
        const { stage } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_TAKEN]);

        expect(stage.chairMoving(TAKER_SEAT)).toBe("chair-taken");
        expect(stage.chairMoving(OTHER_SEAT)).toBeNull();

        vi.advanceTimersByTime(SIT_MILLISECONDS - 1);
        expect(stage.chairMoving(TAKER_SEAT)).toBe("chair-taken");

        vi.advanceTimersByTime(1);
        expect(stage.chairMoving(TAKER_SEAT)).toBeNull();
    });

    it("gives way to the next update, whose chairs move for their own time", async () => {
        const { stage } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_TAKEN]);

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_STOOD]);

        expect(stage.chairMoving(TAKER_SEAT)).toBe("chair-stood");
        vi.advanceTimersByTime(EMPTY_MILLISECONDS);
        expect(stage.chairMoving(TAKER_SEAT)).toBeNull();
    });

    it("ends with an update that moves no chair", async () => {
        const { stage } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_TAKEN]);

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [AUCTION_ENDED]);

        expect(stage.chairMoving(TAKER_SEAT)).toBeNull();
    });

    it("stands still when the device asks for reduced motion and the player has not overridden it", async () => {
        const { stage } = await stageOnAPage({});

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_TAKEN]);

        expect(stage.chairMoving(TAKER_SEAT)).toBeNull();
    });

    it("stands still while the window is hidden", async () => {
        const { stage } = await stageOnAPage(MOVING, { hidden: true });

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_TAKEN]);

        expect(stage.chairMoving(TAKER_SEAT)).toBeNull();
    });

    it.each([
        {
            name: "the window jumps",
            end: (stage: Awaited<ReturnType<typeof stageOnAPage>>["stage"]) => {
                stage.jumpStage();
            },
        },
        {
            name: "the page resets",
            end: (stage: Awaited<ReturnType<typeof stageOnAPage>>["stage"]) => {
                stage.resetStage();
            },
        },
        {
            name: "a page sees its first table",
            end: (stage: Awaited<ReturnType<typeof stageOnAPage>>["stage"]) => {
                stage.receiveOnStage(undefined, []);
            },
        },
    ])("stands still at once when $name", async ({ end }) => {
        const { stage } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [CHAIR_TAKEN]);

        end(stage);

        expect(stage.chairMoving(TAKER_SEAT)).toBeNull();
    });
});

describe("the look at a pile's last trick", () => {
    it("holds the seat looked at until the player stops", async () => {
        const { stage } = await stageOnAPage(MOVING);

        expect(stage.lookingAt()).toBeNull();
        stage.lookAtLastTrick(LOOKED_AT_SEAT);
        expect(stage.lookingAt()).toBe(LOOKED_AT_SEAT);
        stage.stopLooking();

        expect(stage.lookingAt()).toBeNull();
    });

    it("ends with the next card laid and with the first table of a page, not with other news", async () => {
        const { stage } = await stageOnAPage(MOVING);
        stage.lookAtLastTrick(LOOKED_AT_SEAT);

        stage.receiveOnStage(TABLE_IN_PLAY, [AUCTION_ENDED]);
        expect(stage.lookingAt()).toBe(LOOKED_AT_SEAT);
        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED]);
        expect(stage.lookingAt()).toBeNull();

        stage.lookAtLastTrick(LOOKED_AT_SEAT);
        stage.receiveOnStage(undefined, []);
        expect(stage.lookingAt()).toBeNull();
    });
});

describe("the viewer's turn on the page's stage", () => {
    it("sounds once, at once, when no trick is on the move", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_IN_PLAY, [TURN]);
        vi.advanceTimersByTime(REST_MILLISECONDS + GLIDE_MILLISECONDS);

        expect(sweeps()).toBe(TURN_VOICES);
    });

    it("sounds after the swept trick has settled, and not while it moves", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN, TURN]);
        vi.advanceTimersByTime(REST_MILLISECONDS);
        expect(sweeps()).toBe(SWEEP_VOICES);

        vi.advanceTimersByTime(GLIDE_MILLISECONDS);

        expect(sweeps()).toBe(SWEEP_VOICES + TURN_VOICES);
    });

    it("sounds in a hidden window only when the player asked for it there", async () => {
        const quiet = await stageOnAPage(MOVING, { hidden: true });
        const asked = await stageOnAPage({ ...MOVING, turnInBackground: true }, { hidden: true });

        quiet.stage.receiveOnStage(TABLE_IN_PLAY, [TURN]);
        asked.stage.receiveOnStage(TABLE_IN_PLAY, [TURN]);

        expect(quiet.sweeps()).toBe(0);
        expect(asked.sweeps()).toBe(TURN_VOICES);
    });

    it("vibrates once when the player switched vibration on and the device can, and stays quiet otherwise", async () => {
        const buzz = vi.fn();
        const capable = await stageOnAPage({ ...MOVING, vibration: true }, { vibrate: buzz });
        capable.stage.receiveOnStage(TABLE_IN_PLAY, [TURN]);
        const incapable = await stageOnAPage({ ...MOVING, vibration: true });

        expect(() => {
            incapable.stage.receiveOnStage(TABLE_IN_PLAY, [TURN]);
        }).not.toThrow();
        expect(buzz).toHaveBeenCalledExactlyOnceWith([40]);
    });

    it("sounds nothing for the first table of a page", async () => {
        const { stage, sweeps } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_IN_PLAY, [CARD_PLAYED, TAKEN, TURN]);

        stage.receiveOnStage(undefined, []);
        vi.advanceTimersByTime(REST_MILLISECONDS + GLIDE_MILLISECONDS);

        expect(sweeps()).toBe(0);
    });
});

describe.each(Object.values(MOTION_SETS))("the deal on the page's stage in $id", (set) => {
    const IN_THE_SET = { ...MOVING, motionSet: set.id };
    const DEAL_MILLISECONDS = dealSeconds(set) * 1000;

    it("is on and holds the bid keys for a new deal, and is over once the set's deal has been dealt", async () => {
        const { stage } = await stageOnAPage(IN_THE_SET);
        const onAndHolding = (): boolean[] => [stage.isDealing(), stage.dealHoldsTheKeys()];
        expect(onAndHolding()).toEqual([false, false]);

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);
        expect(onAndHolding()).toEqual([true, true]);

        vi.advanceTimersByTime(1);
        expect(onAndHolding()).toEqual([false, false]);
    });

    it("deals no step of a new deal until its cards leave the deck, however late they do", async () => {
        const { stage } = await stageOnAPage(IN_THE_SET);
        const onAndItsStep = (): unknown[] => [stage.isDealing(), stage.dealStep()];

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
        expect(onAndItsStep()).toEqual([true, null]);

        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);
        expect(onAndItsStep()).toEqual([true, null]);

        stage.dealLeavesTheDeck();
        expect(onAndItsStep()).toEqual([true, 0]);
    });

    it("deals the next step as each one's first packet leaves the deck, from the moment the cards leave it", async () => {
        const { stage } = await stageOnAPage(IN_THE_SET);
        const leaves = stepsEndAfter(set)
            .slice(0, -1)
            .map((seconds) => seconds * 1000);
        let passed = 0;
        const stepAt = (milliseconds: number): number | null => {
            vi.advanceTimersByTime(milliseconds - passed);
            passed = milliseconds;
            return stage.dealStep();
        };
        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
        // The page is slow to play the deal: counted from its cue, the last step's packets would leave by now.
        vi.advanceTimersByTime(Math.ceil(leaves.at(-1) as number));

        stage.dealLeavesTheDeck();

        expect(leaves.map((at) => [stepAt(Math.floor(at) - 1), stepAt(Math.ceil(at))])).toEqual([
            [0, 1],
            [1, 2],
            [2, 3],
        ]);
    });
});

describe("the deal on the page's stage", () => {
    const DEAL_MILLISECONDS = dealSeconds(MOTION_SETS.verspielt) * 1000;

    async function dealing() {
        const { stage } = await stageOnAPage(MOVING);
        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
        return stage;
    }

    // A deal whose cards have left the deck, so the stage deals its steps.
    async function dealingItsSteps() {
        const stage = await dealing();
        stage.dealLeavesTheDeck();
        return stage;
    }

    it("lasts its whole length from the moment its cards leave the deck", async () => {
        const stage = await dealing();
        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);

        stage.dealLeavesTheDeck();
        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);
        expect(stage.isDealing()).toBe(true);

        vi.advanceTimersByTime(1);
        expect(stage.isDealing()).toBe(false);
    });

    it("has dealt every step once the last card has landed, while the own cards still turn and sort", async () => {
        const stage = await dealingItsSteps();
        const [landed, ...before] = stepsEndAfter(MOTION_SETS.verspielt).reverse();

        vi.advanceTimersByTime(Math.ceil((landed as number) * 1000));

        expect(stage.dealStep()).toBe(before.length + 1);
        expect(stage.isDealing()).toBe(true);
    });

    it("deals no step of a deal that follows another until its cards leave the deck, then its first again", async () => {
        const stage = await dealingItsSteps();
        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);
        const before = stage.dealStep();

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
        const followed = stage.dealStep();
        stage.dealLeavesTheDeck();

        expect(before).toBeGreaterThan(0);
        expect([followed, stage.dealStep()]).toEqual([null, 0]);
    });

    it("starts over with a deal that follows another", async () => {
        const stage = await dealing();
        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);
        vi.advanceTimersByTime(DEAL_MILLISECONDS - 1);

        expect(stage.isDealing()).toBe(true);
    });

    it("is not on for the first table of a page, as after a reload or a reconnect", async () => {
        const stage = await dealing();

        stage.receiveOnStage(undefined, []);

        expect(stage.isDealing()).toBe(false);
    });

    it("is not on for news that deals nothing", async () => {
        const { stage } = await stageOnAPage(MOVING);

        stage.receiveOnStage(TABLE_IN_PLAY, [AUCTION_ENDED]);

        expect(stage.isDealing()).toBe(false);
    });

    it.each([
        { page: "on a page no motion set is in force on", open: () => stageOnAPage({}) },
        { page: "for a deal that arrives in a hidden window", open: () => stageOnAPage(MOVING, { hidden: true }) },
    ])("is not on, and holds no key, $page", async ({ open }) => {
        const { stage } = await open();

        stage.receiveOnStage(TABLE_BETWEEN_HANDS, [DEALT]);

        expect(stage.isDealing()).toBe(false);
        expect(stage.dealHoldsTheKeys()).toBe(false);
    });

    it.each([
        { when: "it is ended", by: "endDealing" },
        { when: "the window turns hidden", by: "jumpStage" },
    ] as const)("is over at once, deals no step and holds no key when $when", async ({ by }) => {
        const stage = await dealingItsSteps();

        stage[by]();

        expect(stage.isDealing()).toBe(false);
        expect(stage.dealStep()).toBeNull();
        expect(stage.dealHoldsTheKeys()).toBe(false);
    });

    it("holds no key once the player turns the motion off, though the deal's time has not passed", async () => {
        const stage = await dealing();
        const { changeSetting } = await import("#lib/settings.svelte.ts");

        changeSetting("replayMotion", false);

        expect(stage.dealHoldsTheKeys()).toBe(false);
    });
});

describe("a run of words on the page's stage", () => {
    const RUN: BidRun = {
        seed: "table/1/8",
        words: [
            { step: 0, action: "bid" },
            { step: 1, action: "hold" },
            { step: 2, action: "bid" },
        ],
        tables: [],
    };
    const LAST = RUN.words.length - 1;
    const VERSPIELT = { ...MOVING, motionSet: "verspielt" };
    const PACE = runPace(MOTION_SETS.verspielt.bids, RUN.seed, RUN.words);
    // When a word is told and when the run is over, counted from its first word; a timer drops the part of a
    // millisecond.
    const toldAt = (word: number): number => Math.floor((PACE.told[word] as number) * 1000);
    const OVER_AT = Math.floor(PACE.over * 1000);
    // No key but the deal's bid keys waits on motion longer than this.
    const A_KEY_WAITS_AT_MOST_MILLISECONDS = 1600;
    const LONG_RUN: BidRun = {
        ...RUN,
        words: Array.from({ length: 21 }, (_, step) => ({ step, action: step % 2 === 0 ? "bid" : "hold" })),
    };
    const MOVED_ON = "moved on";

    // The stand-in page notes each word it is told, how long that word's voice has, and when the table moves on.
    function listening() {
        const events: (number | typeof MOVED_ON)[] = [];
        const voiceHas: number[] = [];
        return {
            events,
            voiceHas,
            telling: {
                tell: (word: number, saidWithinSeconds: number): void => {
                    events.push(word);
                    voiceHas.push(saidWithinSeconds);
                },
                moveOn: (): void => {
                    events.push(MOVED_ON);
                },
            },
        };
    }

    it("tells the first word at once and each next one at the instant its pace gives it", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, telling } = listening();

        stage.tellOnStage(RUN, telling);
        expect(events).toEqual([0]);

        vi.advanceTimersByTime(toldAt(1) - 1);
        expect(events).toEqual([0]);

        vi.advanceTimersByTime(1);
        expect(events).toEqual([0, 1]);

        vi.advanceTimersByTime(toldAt(LAST) - toldAt(1));
        expect(events).toEqual([0, 1, LAST]);
    });

    it("moves on only once the last word has stood, never in the tick that tells it", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, telling } = listening();
        stage.tellOnStage(RUN, telling);

        vi.advanceTimersByTime(OVER_AT - 1);
        expect(events).toEqual([0, 1, LAST]);

        vi.advanceTimersByTime(1);
        expect(events).toEqual([0, 1, LAST, MOVED_ON]);
    });

    it("gives the voice of each word the time until the next word, and the voice of the last word no end", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { voiceHas, telling } = listening();
        const [first, second, last] = PACE.told as [number, number, number];

        stage.tellOnStage(RUN, telling);
        vi.runAllTimers();

        expect(voiceHas).toEqual([second - first, last - second, Infinity]);
    });

    it.each(Object.keys(MOTION_SETS))(
        "has told a run of 21 words and moved on within the time a key may wait, in the set %s",
        async (motionSet) => {
            const { stage } = await stageOnAPage({ ...MOVING, motionSet });
            const { events, telling } = listening();

            stage.tellOnStage(LONG_RUN, telling);
            vi.advanceTimersByTime(A_KEY_WAITS_AT_MOST_MILLISECONDS);

            expect(events).toEqual([...LONG_RUN.words.map(({ step }) => step), MOVED_ON]);
            expect(stage.tableSpeaks()).toBe(false);
        },
    );

    it("tells a muted seat and a hearing seat the words at the same instants, though only one of them speaks", async () => {
        const toldOn = async (muted: boolean) => {
            const { stage } = await stageOnAPage(VERSPIELT);
            const port = new FakePort();
            const sound = soundAt(port, { voice: true, muted, motion: "verspielt", now: () => Date.now() / 1000 });
            const startedAt = Date.now();
            const instants: number[] = [];
            const note = (): void => {
                instants.push(Date.now() - startedAt);
            };
            stage.tellOnStage(LONG_RUN, {
                tell: (_word, saidWithinSeconds) => {
                    note();
                    sound.forCues([BID_EIGHTEEN], tableSeenFrom(OWN_SEAT), saidWithinSeconds);
                },
                moveOn: note,
            });
            vi.runAllTimers();
            return { instants, spoke: port.spoken.length };
        };

        const hearing = await toldOn(false);
        const muted = await toldOn(true);

        expect(hearing.spoke).toBeGreaterThan(0);
        expect(muted.spoke).toBe(0);
        expect(hearing.instants).toHaveLength(LONG_RUN.words.length + 1);
        expect(hearing.instants).toEqual(muted.instants);
    });

    it("speaks from its first word until its last, whose keys are live while it still stands", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, telling } = listening();
        expect(stage.tableSpeaks()).toBe(false);

        stage.tellOnStage(RUN, telling);
        vi.advanceTimersByTime(toldAt(LAST) - 1);
        expect(stage.tableSpeaks()).toBe(true);

        vi.advanceTimersByTime(1);

        expect(events).toEqual([0, 1, LAST]);
        expect(stage.tableSpeaks()).toBe(false);
    });

    it("is over before the table moves on, which may bring the next run", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const second = listening();
        const speakingAsItMovesOn: boolean[] = [];

        stage.tellOnStage(RUN, {
            tell: () => undefined,
            moveOn: () => {
                speakingAsItMovesOn.push(stage.tableSpeaks());
                stage.tellOnStage(RUN, second.telling);
            },
        });
        vi.runAllTimers();

        expect(speakingAsItMovesOn).toEqual([false]);
        expect(second.events).toEqual([0, 1, LAST, MOVED_ON]);
    });

    it("tells its last word at once and moves on when the window is hidden, and nothing after it", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, voiceHas, telling } = listening();
        stage.tellOnStage(RUN, telling);

        stage.jumpStage();

        expect(events).toEqual([0, LAST, MOVED_ON]);
        expect(voiceHas.at(-1)).toBe(Infinity);
        expect(stage.tableSpeaks()).toBe(false);

        vi.runAllTimers();
        expect(events).toEqual([0, LAST, MOVED_ON]);
    });

    it("moves on at once when the window is hidden while the last word stands", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, telling } = listening();
        stage.tellOnStage(RUN, telling);
        vi.advanceTimersByTime(toldAt(LAST));

        stage.jumpStage();

        expect(events).toEqual([0, 1, LAST, MOVED_ON]);

        vi.runAllTimers();
        expect(events).toEqual([0, 1, LAST, MOVED_ON]);
    });

    it("tells its last word in place of the next and moves on once the stage has stopped moving", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, telling } = listening();
        stage.tellOnStage(RUN, telling);

        (document as { hidden: boolean }).hidden = true;
        vi.advanceTimersByTime(toldAt(1));

        expect(events).toEqual([0, LAST, MOVED_ON]);
        expect(stage.tableSpeaks()).toBe(false);
    });

    it("tells its last word and moves on at once on a stage that does not move", async () => {
        const { stage } = await stageOnAPage({});
        const { events, telling } = listening();

        stage.tellOnStage(RUN, telling);

        expect(events).toEqual([LAST, MOVED_ON]);
        expect(stage.tableSpeaks()).toBe(false);
    });

    it("tells no word more and moves on to nothing once the table is shown as it stands", async () => {
        const { stage } = await stageOnAPage(VERSPIELT);
        const { events, telling } = listening();
        stage.tellOnStage(RUN, telling);

        stage.resetStage();
        vi.runAllTimers();

        expect(events).toEqual([0]);
        expect(stage.tableSpeaks()).toBe(false);
    });

    it("jumps past nothing while no run is told", async () => {
        const { stage } = await stageOnAPage(MOVING);

        stage.jumpStage();

        expect(stage.tableSpeaks()).toBe(false);
    });
});
