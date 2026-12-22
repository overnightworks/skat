import { SvelteSet } from "svelte/reactivity";
import { isFramedInCallMode } from "#lib/callFrame.ts";

const seeThroughSeats = new SvelteSet<number>();
const greeting = $state({ received: false });

/**
 * What the page holds of the call it is framed in, which both surfaces read: whether the page lies in a call's frame,
 * which its address says at each read, as a frame can leave a call-mode table for another page without a reload,
 * whether the call has greeted it, and the chairs that show the call's video through, by seat. Only `CallSeats.svelte`
 * changes them, through the functions below.
 */
export const call: {
    readonly framed: boolean;
    readonly greeted: boolean;
    readonly seeThrough: ReadonlySet<number>;
} = {
    get framed() {
        return isFramedInCallMode();
    },
    get greeted() {
        return greeting.received;
    },
    seeThrough: seeThroughSeats,
};

/** The call's first valid greeting reached the page. */
export function greetedByCall(): void {
    greeting.received = true;
}

/** The chairs that show the call's video through now; a frame that finds the same chairs changes nothing, so it wakes nothing. */
export function showThrough(seats: ReadonlySet<number>): void {
    for (const seat of [...seeThroughSeats]) if (!seats.has(seat)) seeThroughSeats.delete(seat);
    for (const seat of seats) seeThroughSeats.add(seat);
}

/** The page leaves the call: nobody has greeted it and no chair shows the video. */
export function endCall(): void {
    greeting.received = false;
    seeThroughSeats.clear();
}
