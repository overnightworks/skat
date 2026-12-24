import type { BidRun } from "./bidRun.ts";
import { outcomeSeal, type Closing, type RunTelling, type Seal } from "./closingHand.ts";
import { isChairCue, type ChairCue, type Cue } from "./cues.ts";
import { MOTION_SETS, type MotionSet } from "./motionSets.ts";
import { currentSettings, motionInForce } from "./settings.svelte.ts";
import {
    advance,
    chairMoveMilliseconds,
    jump,
    receive,
    SETTLED,
    timingOf,
    type StageState,
    type Step,
} from "./stage.ts";
import { soundForGlide, soundForTurn } from "./tableSound.ts";
import { runPace } from "./takt/bids.ts";
import { dealSeconds, stepsEndAfter } from "./takt/deal.ts";
import type { LastTrick, Table } from "../routes/(start)/tables.ts";

// The one stage of the page's table: the pacing of the trick that is on the move, apart from the received table.
let stage: StageState = $state(SETTLED);
// The seat whose pile's last trick the player looks at again, or none.
let looking: number | null = $state(null);
let timer: ReturnType<typeof setTimeout> | undefined;
// What the page does with the result of the hand whose last trick the stage moves, once the stage has settled.
let showResult: (() => void) | undefined;
// Whether the declarer of the hand whose last trick the stage moves won it, none in a Ramsch.
let closingWon = $state<boolean | null>(null);
// The chairs that changed hands in the latest update, while their motion lasts.
let moving: readonly ChairCue[] = $state([]);
let movingTimer: ReturnType<typeof setTimeout> | undefined;
// The new deal the page plays, none while nothing is dealt, and a table that is shown as it stands never deals. Its step
// is the one whose packets leave the deck, counted from the first: none until the cards leave the deck, and one past the
// last once every card has landed while the deal still lasts.
let dealing = $state.raw<{ readonly step: number | null } | null>(null);
let dealTimer: ReturnType<typeof setTimeout> | undefined;
// Whether the table tells the words of a run, of which it has not told the last.
let speaking = $state(false);
let tellTimer: ReturnType<typeof setTimeout> | undefined;
// Ends the run on the stage at once: its last word, if that is still to tell, and the table moves on.
let endTelling: (() => void) | undefined;
const MILLISECONDS = 1000;

// The cues are those of the update that brought the step, which the turn waits for when it is shown at once.
function apply(step: Step, cues: readonly Cue[] = []): void {
    clearTimeout(timer);
    stage = step.stage;
    if (step.beats.includes("glide-started")) soundForGlide();
    if (step.beats.includes("turn-shown")) soundForTurn(cues);
    if (step.beats.includes("result-shown")) {
        const show = showResult;
        showResult = undefined;
        show?.();
    }
    if (stage.phase === "settled") return;
    const phaseEnds = stage.until;
    timer = setTimeout(() => {
        apply(advance(stage, phaseEnds));
    }, phaseEnds - Date.now());
}

/** The pacing now; a trick on the move shows apart from the received table. */
export function currentStage(): StageState {
    return stage;
}

/**
 * The card that took the trick on the move, once the trick has lain and the card lifts: its seat, and the seal it
 * carries when the trick closes a declared hand. Nothing while the trick lands and lies, and while none moves.
 */
export function takingCard(): { seat: number; seal: Seal | null } | null {
    if (stage.phase !== "lifting" && stage.phase !== "gliding") return null;
    return { seat: (stage.trick as LastTrick).taker_seat, seal: stage.resultPending ? outcomeSeal(closingWon) : null };
}

/** The seat a finished trick glides to, while it glides. */
export function sweepingTo(): number | null {
    return stage.phase === "gliding" ? (stage.trick as LastTrick).taker_seat : null;
}

/** Whether the table waits for a trick to settle, so nobody is on turn yet. */
export function trickIsMoving(): boolean {
    return stage.phase !== "settled";
}

/** What happened to the chair of a seat while its motion lasts, or none. */
export function chairMoving(seat: number): ChairCue["kind"] | null {
    return moving.find((cue) => cue.seat === seat)?.kind ?? null;
}

function stopChairs(): void {
    clearTimeout(movingTimer);
    moving = [];
}

function stopTelling(): void {
    clearTimeout(tellTimer);
    endTelling = undefined;
    speaking = false;
}

/** Whether the table tells the words of a run, so nobody says a word of their own until its last. */
export function tableSpeaks(): boolean {
    return speaking;
}

/**
 * Tells the words of a run one after another at the pace of its set, which is drawn from the game's seed and the words
 * alone, so every seat tells them at the same instants whatever its voice says: the first word at once, and the table
 * moves on once the last has stood. A word's voice has until the next word is told, and the last word's has no end. The
 * keys are live from the last word. A stage that stops moving meanwhile tells the last word at once and moves on.
 */
export function tellOnStage(run: BidRun, { tell, moveOn }: RunTelling): void {
    stopTelling();
    const last = run.words.length - 1;
    const startedAt = Date.now();
    const bids = motionOnStage()?.bids;
    const pace = bids && runPace(bids, run.seed, run.words);
    // The table may move on to the next run, so this one is over before it does.
    const end = (): void => {
        const untold = speaking;
        stopTelling();
        if (untold) tell(last, Infinity);
        moveOn();
    };
    const at = (seconds: number, then: () => void): void => {
        tellTimer = setTimeout(then, startedAt + seconds * MILLISECONDS - Date.now());
    };
    const step = (word: number): void => {
        if (pace === undefined || !stageMoves()) {
            end();
        } else if (word === last) {
            speaking = false;
            tell(last, Infinity);
            at(pace.over, end);
        } else {
            const next = pace.told[word + 1] as number;
            tell(word, next - (pace.told[word] as number));
            at(next, () => {
                step(word + 1);
            });
        }
    };
    speaking = true;
    endTelling = end;
    step(0);
}

/** The first table of a page, a reconnect and a table left behind show at once, as the received table says. */
export function resetStage(): void {
    clearTimeout(timer);
    stopTelling();
    showResult = undefined;
    stage = SETTLED;
    looking = null;
    stopChairs();
    endDealing();
}

/** Whether the cards of a new deal fly in now, so only a deal this page saw moves them. */
export function isDealing(): boolean {
    return dealing !== null;
}

/**
 * The step of the deal whose packets leave the deck now, counted from the first; one past the last once every card
 * has landed, while the own cards still turn and sort; none while nothing is dealt and until the deal's cards leave
 * the deck.
 */
export function dealStep(): number | null {
    return dealing?.step ?? null;
}

/** Ends the deal at once, so every card lies where it rests; nothing while none deals. */
export function endDealing(): void {
    clearTimeout(dealTimer);
    dealing = null;
}

// A deal lasts as long as its timeline in the set the stage moves in, and one timer walks it. Until its cards leave the
// deck it deals no step, so no step is dealt ahead of its packets on a page that is slow to play them, and it is over
// by itself all the same, since a look that plays no deal never tells that they leave. From there each step is dealt
// until it is over, and after the last every step is dealt until the deal is. A stage that does not move deals nothing.
function startDealing({ cardsLeave }: { cardsLeave: boolean }): void {
    endDealing();
    const set = motionOnStage();
    if (set === undefined) return;
    const startedAt = Date.now();
    const ends = [...(cardsLeave ? stepsEndAfter(set) : []), dealSeconds(set)];
    const deal = (part: number): void => {
        const end = ends[part] as number;
        dealing = { step: cardsLeave ? part : null };
        dealTimer = setTimeout(
            () => {
                // A deal that is over as its last card lands has no time in which every step is dealt.
                if ((ends[part + 1] ?? end) > end) deal(part + 1);
                else endDealing();
            },
            startedAt + end * MILLISECONDS - Date.now(),
        );
    };
    deal(0);
}

/**
 * The page starts to move the deal's cards now: the deal lasts its whole length from here, so a page that was slow to
 * draw the new hand holds the bid keys until its last card has landed, and its steps are dealt from here, the first
 * at once. The deal's moment calls it once as it plays a deal, so no step of a deal is dealt twice.
 */
export function dealLeavesTheDeck(): void {
    startDealing({ cardsLeave: true });
}

function motionSetInForce(): MotionSet | undefined {
    const motion = motionInForce();
    return motion === undefined ? undefined : MOTION_SETS[motion];
}

/**
 * Whether the deal holds the bid keys: the one moment a key waits for, at most as long as the deal lasts and only
 * while a motion set is in force. Every other key and every fact of the table stands at once.
 */
export function dealHoldsTheKeys(): boolean {
    return isDealing() && motionSetInForce() !== undefined;
}

/** Whether the stage moves a trick now: a hidden window and a device without motion show every table at once. */
export function stageMoves(): boolean {
    return timingOf(motionSetInForce(), document.hidden) !== null;
}

/** The motion set a moment of the table plays in now; none while the stage does not move, where everything shows at once. */
export function motionOnStage(): MotionSet | undefined {
    return stageMoves() ? motionSetInForce() : undefined;
}

/**
 * The update `cues` brought to the table that followed `previous`. `closing` is given for the cues of the trick that
 * closes the hand: the stage shows its result once that trick has rested and swept, or at once when it does not move.
 */
export function receiveOnStage(previous: Table | undefined, cues: readonly Cue[], closing?: Closing): void {
    if (previous === undefined) {
        resetStage();
        return;
    }
    if (cues.some((cue) => cue.kind === "card-played")) looking = null;
    if (cues.some((cue) => cue.kind === "dealt")) startDealing({ cardsLeave: false });
    const timing = timingOf(motionSetInForce(), document.hidden);
    stopChairs();
    const chairMilliseconds = chairMoveMilliseconds(cues, timing);
    if (chairMilliseconds > 0) {
        moving = cues.filter(isChairCue);
        movingTimer = setTimeout(stopChairs, chairMilliseconds);
    }
    showResult = closing?.whenResultShown;
    closingWon = closing?.declarerWon ?? null;
    apply(
        receive(stage, {
            cues,
            before: previous.hand?.playing ?? null,
            timing,
            mode: currentSettings().lastTrick,
            closing: closing !== undefined,
            now: Date.now(),
        }),
        cues,
    );
}

/** A hidden window shows the received table at once. */
export function jumpStage(): void {
    endTelling?.();
    stopChairs();
    endDealing();
    apply(jump(stage));
}

/** Shows the received table at once whenever the window turns hidden, until the returned function ends it; a surface runs it from `onMount`. */
export function jumpStageWhenHidden(): () => void {
    const hide = (): void => {
        if (document.hidden) jumpStage();
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
        document.removeEventListener("visibilitychange", hide);
    };
}

/** The seat whose pile's last trick is shown again, or none. */
export function lookingAt(): number | null {
    return looking;
}

export function lookAtLastTrick(seat: number): void {
    looking = seat;
}

export function stopLooking(): void {
    looking = null;
}
