import type { Attachment } from "svelte/attachments";
import { SvelteMap } from "svelte/reactivity";
import type { TileReading } from "#lib/callSeats.ts";
import { placeOf } from "#lib/takt/player.ts";
import type { Place } from "#lib/takt/timeline.ts";
import type { Card } from "../../routes/(start)/tables.ts";

/**
 * A place of the table a moment leaves from, arrives at or plays on. A look marks each on an element it draws. Most are
 * one card wide: the card a seat laid to the trick, one back of the cards a chair holds hidden, the top card arriving on
 * a seat's pile, and each card held face up, which is one of the viewer's own hand or of a hand that lies open. Each
 * card that shows its back is a place too: every back of the cards a chair holds hidden, counted along its fan, and
 * every card of the skat on the felt. The dealer's deck is the one place a deal's cards leave from, which lies on the
 * felt only while the table deals.
 *
 * Four are no card: a seat's `chair`, which is its portrait, the `felt` a throw lands on, the `table` a jolt shakes, and
 * each `thrown` thing drawn on the felt, told by its throw's number. A call that is framed in reads the box, the
 * `--call-tile-shape` and the corner radii of each seat's `chair`, so a look marks as `chair` the element its video
 * would fill.
 */
export type Anchor =
    | { readonly role: "trick-slot" | "backs" | "pile" | "chair"; readonly seat: number }
    | { readonly role: "held"; readonly card: Card }
    | { readonly role: "back"; readonly seat: number; readonly index: number }
    | { readonly role: "skat"; readonly index: number }
    | { readonly role: "thrown"; readonly number: number }
    | { readonly role: "deck" }
    | { readonly role: "felt" }
    | { readonly role: "table" };

/**
 * What a look paints opaque behind the table, which a call cuts its windows out of. Unlike an anchor, it is marked on any
 * number of elements at once: a look draws one or several, and each is clipped; no moment asks where it is.
 */
export interface Backdrop {
    readonly role: "backdrop";
}

/** The table a jolt shakes. */
export const TABLE: Anchor = { role: "table" };

/**
 * What a moment moves at an anchor, each marked inside it: the card, its shade on the felt, its back and its player's
 * name; and at a chair the stamp of the word said there, the cowbell that rings over it and its coaster, each named as
 * the role of an animation that plays on it.
 */
export const PARTS = ["card", "shade", "rear", "name", "stamp", "cowbell", "coaster"] as const;
export type Part = (typeof PARTS)[number];

// A game holds each card once, so a held card is told by its suit and rank alone, whoever holds it.
function whoseOf(anchor: Anchor): string | number {
    if (anchor.role === "deck" || anchor.role === "felt" || anchor.role === "table") return "";
    if (anchor.role === "thrown") return anchor.number;
    if (anchor.role === "held") return `${anchor.card.suit}-${anchor.card.rank}`;
    if (anchor.role === "skat") return anchor.index;
    return anchor.role === "back" ? `${String(anchor.seat)}-${String(anchor.index)}` : anchor.seat;
}

const keyOf = (anchor: Anchor, part?: Part): string => [anchor.role, whoseOf(anchor), part ?? ""].join("/");

// What each role and part is marked on now. A moment that waits for a mark reads it here, and so hears it arrive.
const marked = new SvelteMap<string, Element>();
const attachments = new Map<string, Attachment>();

/**
 * The attachment by which a look marks the element it draws for `anchor`, or for one `part` of it. An equal anchor and
 * part give the same attachment, so an element stays marked while the look draws the scene anew.
 */
export function marks(anchor: Backdrop): Attachment<HTMLElement>;
export function marks(anchor: Anchor, part?: Part): Attachment;
export function marks(anchor: Anchor | Backdrop, part?: Part): Attachment<HTMLElement> {
    if (anchor.role === "backdrop") return markedAsBackdrop;
    const key = keyOf(anchor, part);
    const known = attachments.get(key);
    if (known !== undefined) return known;
    const attachment: Attachment = (element) => {
        marked.set(key, element);
        return () => {
            // The element that takes a role over may be marked before the one that held it is taken away.
            if (marked.get(key) === element) marked.delete(key);
        };
    };
    attachments.set(key, attachment);
    return attachment;
}

/** Where the element marked for `anchor` is drawn now; nothing while no look marks it. */
export function placeAt(anchor: Anchor): Place | undefined {
    const element = marked.get(keyOf(anchor));
    return element && placeOf(element);
}

/** Where an element stands on the page as plain numbers: its top-left corner and its size. */
export interface Box {
    readonly left: number;
    readonly top: number;
    readonly width: number;
    readonly height: number;
}

/**
 * The box the element marked for `anchor`, or for one `part` of it, is drawn in now, as the page shows it; nothing
 * while no look marks it.
 */
export function boxAt(anchor: Anchor, part?: Part): Box | undefined {
    const element = marked.get(keyOf(anchor, part));
    if (element === undefined) return undefined;
    const { left, top, width, height } = element.getBoundingClientRect();
    return { left, top, width, height };
}

/** What is marked for `anchor`, or for one `part` of it; nothing while no look marks it. */
export function partAt(anchor: Anchor, part?: Part): Element | undefined {
    return marked.get(keyOf(anchor, part));
}

/** What a call is told of the element marked as a seat's `chair`: where it stands, how its video is drawn in it and its corners. */
export type TileRead = Pick<TileReading, "rect" | "shape" | "radii">;

const corner = (text: string): number => (text.endsWith("px") ? Number.parseFloat(text) : Number.NaN);

/** The box, `--call-tile-shape` and computed corner radii of the element marked as the `chair` of `seat`; nothing while no look marks it. */
export function tileAt(seat: number): TileRead | undefined {
    const element = marked.get(keyOf({ role: "chair", seat }));
    if (element === undefined) return undefined;
    const { left, top, width, height } = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    return {
        rect: { x: left, y: top, width, height },
        shape: style.getPropertyValue("--call-tile-shape").trim(),
        radii: {
            tl: corner(style.borderTopLeftRadius),
            tr: corner(style.borderTopRightRadius),
            br: corner(style.borderBottomRightRadius),
            bl: corner(style.borderBottomLeftRadius),
        },
    };
}

// Every element a look marks as a backdrop: a look marks several, and the page of today's surface one for each chair that
// is the viewer's own.
const backdrops = new Set<HTMLElement>();
const clipsWritten = new WeakMap<HTMLElement, string>();

const markedAsBackdrop: Attachment<HTMLElement> = (element) => {
    backdrops.add(element);
    return () => {
        backdrops.delete(element);
    };
};

/**
 * Writes onto each backdrop the clip `clipFor` gives for the box it stands in; an empty clip leaves it whole. A backdrop
 * is written only when its clip differs from the one written last.
 */
export function clipBackdrops(clipFor: (owner: Box) => string): void {
    for (const element of backdrops) {
        const { left, top, width, height } = element.getBoundingClientRect();
        const clip = clipFor({ left, top, width, height });
        if (clip === (clipsWritten.get(element) ?? "")) continue;
        clipsWritten.set(element, clip);
        if (clip === "") element.style.removeProperty("clip-path");
        else element.style.setProperty("clip-path", clip);
    }
}
