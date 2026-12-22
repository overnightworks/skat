import { SvelteSet } from "svelte/reactivity";
import { isFramedInCallMode } from "#lib/callFrame.ts";

const placedKeys = new SvelteSet<string>();
const seeThroughSeats = new SvelteSet<number>();

/**
 * What the page holds of the call it is framed in, which both surfaces read: whether the page lies in a call's frame,
 * which its address says at each read, as a frame can leave a call-mode table for another page without a reload,
 * whether the call has greeted it, the person keys the call placed, and the chairs that show the call's video through,
 * by seat. Only `CallSeats.svelte` changes them, through the functions below.
 */
export const call: {
    readonly framed: boolean;
    greeted: boolean;
    readonly placed: ReadonlySet<string>;
    readonly seeThrough: ReadonlySet<number>;
} = $state({
    get framed() {
        return isFramedInCallMode();
    },
    greeted: false,
    placed: placedKeys,
    seeThrough: seeThroughSeats,
});

/** The person keys the call placed, as far as the last posted seats carry them. */
export function placeKeys(keys: ReadonlySet<string>): void {
    placedKeys.clear();
    for (const key of keys) placedKeys.add(key);
}

/** The chairs that show the call's video through now; a frame that finds the same chairs changes nothing, so it wakes nothing. */
export function showThrough(seats: ReadonlySet<number>): void {
    for (const seat of [...seeThroughSeats]) if (!seats.has(seat)) seeThroughSeats.delete(seat);
    for (const seat of seats) seeThroughSeats.add(seat);
}

/** The page leaves the call: nobody has greeted it, nothing is placed and no chair shows the video. */
export function endCall(): void {
    call.greeted = false;
    placedKeys.clear();
    seeThroughSeats.clear();
}
