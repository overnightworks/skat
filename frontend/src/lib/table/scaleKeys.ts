import type { ScaleValue } from "#lib/bidBar.ts";
import type { HTMLButtonAttributes } from "svelte/elements";
import { HOLD_MILLISECONDS, type BidChoice } from "./bidChoice.svelte.ts";

/** The ring fills in the time the hold takes. */
export function fillsWhileHeld(ring: HTMLElement): void {
    ring.style.setProperty("--hold-time", `${String(HOLD_MILLISECONDS)}ms`);
}

/** The keyboard's value moves to the middle, clear of the fades; a pointer's press stays under the finger. */
export function centresForTheKeyboard({ currentTarget }: FocusEvent & { currentTarget: HTMLElement }): void {
    if (currentTarget.matches(":focus-visible")) currentTarget.scrollIntoView({ block: "nearest", inline: "center" });
}

/** What a scale value's key does with the finger and the keyboard: press and hold may pick, a tap picks. */
export function scaleKeyHandlers(
    bid: BidChoice,
    value: ScaleValue,
): Pick<
    HTMLButtonAttributes,
    "onfocus" | "onpointerdown" | "onpointerup" | "onpointerleave" | "onpointercancel" | "onclick"
> {
    return {
        onfocus: centresForTheKeyboard,
        onpointerdown: () => {
            bid.press(value);
        },
        onpointerup: bid.release,
        onpointerleave: bid.release,
        onpointercancel: bid.release,
        onclick: (event) => {
            bid.tap(value, event.detail);
        },
    };
}
