import type { BidBar, ScaleValue } from "#lib/bidBar.ts";
import { tableSpeaks } from "#lib/stage.svelte.ts";
import { words } from "#lib/words.ts";
import type { AuctionAction, PlanChoice, PlanKind } from "../../routes/(start)/tables.ts";
import type { BidPart } from "./auction.ts";
import type { AuctionIntents } from "./intents.ts";

// A value above his cards is picked by a hold of this length, so a slip of the finger sets nothing high.
export const HOLD_MILLISECONDS = 600;
export const TAKEN_BACK_MILLISECONDS = 2000;
const TAKEN_BACK: Record<PlanKind, string> = {
    limit: words["bid.limitCleared"],
    pass: words["bid.takenBack"],
    jump: words["bid.takenBack"],
};

let spoken = $state("");

/** The sentence the bid control's plan taken back says aloud, empty while none is. */
export function bidSentence(): string {
    return spoken;
}

/**
 * What the bid control holds between taps: the open scale, a picked value, the press that may become a pick, the word of
 * a plan taken back for a moment and the step under way. Built while a component initialises, since it ends its timers
 * with it.
 */
export class BidChoice {
    open = $state(false);
    picked = $state<number | null>(null);
    held = $state<number | null>(null);
    back = $state<PlanKind | null>(null);

    // A step is under way from the tap until the stream brings a new version; only a refusal ends it sooner.
    #sentAtVersion = $state<number | null>(null);
    #holdTimer: ReturnType<typeof setTimeout> | undefined;
    readonly #part: () => BidPart;
    readonly #send: () => AuctionIntents;

    constructor(part: () => BidPart, send: () => AuctionIntents) {
        this.#part = part;
        this.#send = send;
        // The open scale, a pick and the word of a plan taken back belong to his part in one auction and do not outlive it.
        $effect(() => {
            if (part().bar !== null) return;
            this.open = false;
            this.picked = null;
            this.back = null;
            this.release();
        });
        // A plan taken back says so in its line for a moment.
        $effect(() => {
            if (this.back === null) return;
            const timer = setTimeout(() => {
                this.back = null;
            }, TAKEN_BACK_MILLISECONDS);
            return () => {
                clearTimeout(timer);
            };
        });
        // The table says the sentence aloud, where it says its other words.
        $effect(() => {
            spoken = this.sentence;
            return () => {
                spoken = "";
            };
        });
        $effect(() => () => {
            this.release();
        });
    }

    /** While the table tells the words of a run, his keys are those of the table before it and say nothing. */
    get disabled(): boolean {
        return this.#sentAtVersion === this.#part().version || tableSpeaks();
    }

    /** The sentence a plan taken back says, empty while none is. */
    get sentence(): string {
        return this.back === null ? "" : TAKEN_BACK[this.back];
    }

    async say(action: AuctionAction, value?: number): Promise<void> {
        this.picked = null;
        this.#sentAtVersion = this.#part().version;
        if (!(await this.#send().step(action, value))) this.#sentAtVersion = null;
    }

    // A plan set off his turn moves no version. One set on his turn may have stepped for him: then the keys stay off
    // until the stream brings that version, as after a step of his own.
    async plan(choice: PlanChoice): Promise<void> {
        const from = this.#part().version;
        this.picked = null;
        this.back = null;
        const set = await this.#send().plan(choice);
        if (set === null) return;
        this.back = set.takenBack;
        if (set.version > from) this.#sentAtVersion = from;
    }

    /** „Weg“ says a step on his turn and a plan ahead off it. */
    tapPass(bar: BidBar, ahead: PlanChoice): void {
        void (bar.onTurn ? this.say("pass") : this.plan(ahead));
    }

    toggleScale(): void {
        this.open = !this.open;
        this.picked = null;
    }

    readonly release = (): void => {
        clearTimeout(this.#holdTimer);
        this.held = null;
    };

    press({ value, overHand }: ScaleValue): void {
        this.release();
        if (!overHand) return;
        this.held = value;
        this.#holdTimer = setTimeout(() => {
            this.picked = value;
            this.held = null;
        }, HOLD_MILLISECONDS);
    }

    // A pointer's click counts its presses and the keyboard's counts none: the keyboard cannot slip, so it picks at once.
    tap({ value, overHand }: ScaleValue, presses: number): void {
        if (!overHand || presses === 0) this.picked = value;
    }
}
