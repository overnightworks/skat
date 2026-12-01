import type { DecidingTrick } from "#lib/closingHand.ts";

const RESULT_SAID_MILLISECONDS = 4000;

/**
 * What this page saw of the result: the ordinal of the one that appeared while it watched, the trick that decided a game
 * before its tenth, shown as the stage stood still, and the ordinal whose sentence the table is still saying.
 */
export const resultMoment = $state<{ counted: number | null; still: DecidingTrick | null; said: number | null }>({
    counted: null,
    still: null,
    said: null,
});

let timer: ReturnType<typeof setTimeout> | undefined;

/** A result appeared while the page watched: it counts as fresh, and its sentence stands for a moment. */
export function resultAppeared(ordinal: number): void {
    resultMoment.counted = ordinal;
    resultMoment.said = ordinal;
    clearTimeout(timer);
    timer = setTimeout(() => (resultMoment.said = null), RESULT_SAID_MILLISECONDS);
}

/** The deciding trick of a game that ended before its tenth trick, shown on its result. */
export function stillTrickShown(deciding: DecidingTrick): void {
    resultMoment.still = deciding;
}

/** The table shows no result any more, so the fresh one is gone and its sentence with it. */
export function resultGone(): void {
    resultMoment.counted = null;
    resultMoment.said = null;
    clearTimeout(timer);
}

/** Nothing of a result was seen, as on a table the page has just opened or left. */
export function resetResultMoment(): void {
    resultGone();
    resultMoment.still = null;
}
