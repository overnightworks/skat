import type { Attachment } from "svelte/attachments";

const TAPS = ["pointerdown", "pointerup", "click"] as const;

// A sheet that any tap puts away swallows the taps before they reach the page, so a tap on a card or the felt plays
// nothing; the click that ends a tap closes it. It listens while it is on the page.
export function closeOnAnyTap(close: () => void): Attachment {
    return () => {
        const swallow = (event: Event): void => {
            event.stopPropagation();
            event.preventDefault();
            if (event.type === "click") close();
        };
        for (const type of TAPS) window.addEventListener(type, swallow, { capture: true });
        return () => {
            for (const type of TAPS) window.removeEventListener(type, swallow, { capture: true });
        };
    };
}
