// @vitest-environment jsdom
import { loadKitWords, type KitWords } from "overnightworks-design/words";
import { flushSync, mount, unmount, type ComponentProps } from "svelte";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { cuesBetween } from "#lib/cues.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { declaringAt, table, MIDDLEHAND, REARHAND } from "#lib/cues.fixtures.ts";
import type { SurfaceLook, SurfaceRenderer } from "#lib/looks/look.ts";
import { DEFAULT_MOTION_SET, MOTION_SETS } from "#lib/motionSets.ts";
import { watchDeviceMotion } from "#lib/deviceMotion.svelte.ts";
import { loadSettings } from "#lib/settings.svelte.ts";
import { timingOf, type Timing } from "#lib/stage.ts";
import { currentStage, dealHoldsTheKeys, receiveOnStage, resetStage } from "#lib/stage.svelte.ts";
import { receiveReactions, resetReactions } from "#lib/tableReactions.svelte.ts";
import { OWN_SEAT, tableAwaitingAWord, tableSeenFrom } from "#lib/tableSound.fixtures.ts";
import { dealSeconds } from "#lib/takt/deal.ts";
import type { Card, Hand, Playing, Table } from "../../routes/(start)/tables.ts";
import { reactionsBetween } from "../../routes/(start)/reaction.ts";
import type { AnimationSpec, ChairMomentSpec } from "./animation.ts";
import { markedAt } from "./moments.ts";
import type { TableSurfaceScene } from "./scene.ts";
import { told } from "./scene.ts";
import Surface from "./Surface.svelte";

const MILLISECONDS = 1000;
const MOTION = MOTION_SETS[DEFAULT_MOTION_SET];
const TIMING = timingOf(MOTION, false) as Timing;
const TRICK_TO_ITS_PILE = Math.ceil(TIMING.liesMilliseconds + TIMING.liftedMilliseconds + TIMING.glideMilliseconds) + 1;
const SEVEN: Card = { suit: "karo", rank: "seven" };
const ACE: Card = { suit: "karo", rank: "ace" };
const NINE: Card = { suit: "herz", rank: "nine" };
const TEN: Card = { suit: "herz", rank: "ten" };
const TAKER = MIDDLEHAND;
const DECLARED = { game: "kreuz", hand: false, ouvert: false, announcement: "none" } as const;

// What a thrown emote does in the probe look: it lies where it lands and draws no shape.
const LIES: AnimationSpec = {
    pace: "throw",
    from: "thrower",
    to: "felt",
    shapes: [],
    beats: [{ law: "rest", turn: { least: 0, most: 0 } }],
};
const STIR: ChairMomentSpec = { pace: "tap", beats: [] };

// A look that draws nothing and marks nothing: it keeps the props it is handed and uses none of the table's controls.
const probe = (seen: { props: ComponentProps<SurfaceRenderer> | undefined }): SurfaceLook => {
    const renderer: SurfaceRenderer = (_anchor, props) => {
        seen.props = props;
        return {};
    };
    return {
        name: "look.lampeName",
        renderer,
        pages: () => ({}),
        reactions: { clap: LIES, laugh: LIES, gasp: LIES, fire: LIES, cheers: LIES, knock: LIES },
        chairMoments: { slam: { ...STIR, pace: "stamp" }, swing: { ...STIR, pace: "bell" }, hop: STIR },
    };
};

// The table with the viewer on the seat `OWN_SEAT`, holding `own`.
const holding = (base: Table, own: Card[], changes: Partial<Hand> = {}): Table => ({
    ...base,
    chairs: base.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === OWN_SEAT })),
    hand: { ...(base.hand as Hand), own_cards: own, ...changes },
});

// The table a deal has just brought: the viewer's turn to bid, in an auction that awaits her word.
function dealtTable(): Table {
    const dealt = tableAwaitingAWord(OWN_SEAT);
    return {
        ...dealt,
        hand: { ...(dealt.hand as Hand), auction: auctionWith({ awaiting: "bid", turn_seat: OWN_SEAT }) },
    };
}

describe("a look that marks nothing under the real surface", () => {
    let kitWords: KitWords;
    let mounted: ReturnType<typeof mount> | undefined;
    const seen: { props: ComponentProps<SurfaceRenderer> | undefined } = { props: undefined };
    let page: ComponentProps<typeof Surface> | undefined;

    beforeAll(async () => {
        kitWords = await loadKitWords("de");
    });

    beforeEach(() => {
        vi.useFakeTimers();
        vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: vi.fn() }));
        watchDeviceMotion();
        loadSettings();
        resetStage();
        resetReactions();
        seen.props = undefined;
    });

    afterEach(async () => {
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        resetStage();
        resetReactions();
        vi.useRealTimers();
        vi.unstubAllGlobals();
    });

    const scene = (): TableSurfaceScene => (seen.props as ComponentProps<SurfaceRenderer>).scene;

    function shows(first: Table): void {
        const props = $state<ComponentProps<typeof Surface>>({
            look: probe(seen),
            face: { kind: "table", table: first },
            kitWords,
            streamedVersion: null,
            seatedAgents: "",
        });
        page = props;
        mounted = mount(Surface, { target: document.body, props });
        flushSync();
    }

    // The table the page shows next, as the page's update takes it in: the stage and the reactions first.
    function receives(next: Table): void {
        const shown = page as ComponentProps<typeof Surface>;
        const previous = (shown.face as { table: Table }).table;
        receiveReactions(reactionsBetween(previous, next));
        receiveOnStage(previous, cuesBetween(previous, next));
        shown.face = { kind: "table", table: next };
        flushSync();
    }

    const passTime = (milliseconds: number): void => {
        vi.advanceTimersByTime(milliseconds);
        flushSync();
    };

    it("holds the bid keys while the hand is dealt, then frees them once the stage's deal has run out", () => {
        shows({ ...tableSeenFrom(OWN_SEAT), version: 1 });

        receives(dealtTable());

        expect(markedAt({ role: "deck" })).toBeUndefined();
        expect([dealHoldsTheKeys(), scene().auction.bid.bar]).toEqual([true, null]);
        passTime(Math.ceil(dealSeconds(MOTION) * MILLISECONDS) + 1);
        expect([dealHoldsTheKeys(), scene().auction.bid.bar === null]).toEqual([false, false]);
    });

    it("lets a finished trick rest and then settle into its taker's pile", () => {
        const [first, second] = [
            { seat: 1, card: SEVEN },
            { seat: TAKER, card: ACE },
        ];
        const declaring = { ...declaringAt("declared"), declaration: DECLARED };
        const before = table(5, [7, 7, 8], { declaring, current: [first, second] });
        const taken = table(6, [7, 7, 7], {
            declaring,
            last: { cards: [SEVEN, ACE, NINE], leader_seat: 1, taker_seat: TAKER },
        });
        const pileOfTaker = (): number => scene().trick?.piles.get(TAKER)?.tricks ?? -1;
        shows(before);

        receives({
            ...taken,
            hand: {
                ...(taken.hand as Hand),
                playing: {
                    ...(taken.hand?.playing as Playing),
                    taken: [
                        { seat: 1, tricks: 0 },
                        { seat: TAKER, tricks: 1 },
                        { seat: REARHAND, tricks: 0 },
                    ],
                },
            },
        });

        expect([currentStage().phase, scene().trick?.cards.length, pileOfTaker()]).toEqual(["resting", 3, 0]);
        passTime(TRICK_TO_ITS_PILE);
        expect([currentStage().phase, scene().trick?.cards.length, pileOfTaker()]).toEqual(["settled", 0, 1]);
    });

    it("shows a taken skat and a played card in the hand at once, with no held or skat card marked", () => {
        const dealt = holding(table(5, [10, 10, 10]), [SEVEN, ACE, NINE], { skat_count: 2 });
        shows(dealt);
        expect(scene().skat?.count).toBe(2);

        receives({ ...holding(table(6, [10, 10, 10]), [SEVEN, ACE, NINE, TEN, NINE], { skat_count: 0 }) });

        expect([scene().hand?.cards.length, scene().skat]).toEqual([5, null]);
        receives(holding(table(7, [10, 10, 10]), [SEVEN, ACE, NINE, TEN]));
        expect(scene().hand?.cards.length).toBe(4);
        expect(markedAt({ role: "held", card: SEVEN })).toBeUndefined();
        expect(markedAt({ role: "skat", index: 0 })).toBeUndefined();
    });

    it("announces a thrown reaction and clears it once its stay is over", () => {
        const base = tableSeenFrom(OWN_SEAT);
        shows(base);

        receives({
            ...base,
            version: base.version + 1,
            reactions: [{ number: 1, reaction: "clap", by_seat: OWN_SEAT, by_name: "player 1" }],
        });

        expect([told(scene()), scene().reactions.thrown.length]).toEqual([expect.stringContaining("player 1"), 1]);
        passTime(Math.ceil((MOTION.emoteLandsSeconds + MOTION.emoteRestsSeconds) * MILLISECONDS) + 1);
        expect([told(scene()), scene().reactions.thrown.length]).toEqual([null, 0]);
    });
});
