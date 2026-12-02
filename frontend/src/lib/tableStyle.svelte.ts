import { knownStyle } from "#lib/looks/registry.ts";
import type { StyleId } from "../routes/(start)/tables.ts";

// The style of the table the page shows: the streamed table sets it and every part that draws the look reads it.
let current = $state<StyleId>(knownStyle(null));

export function tableStyle(): StyleId {
    return current;
}

/** A table that has ended carries no style, and a style the registry does not know is none: the page draws the default. */
export function showTableStyle(style: StyleId | null): void {
    current = knownStyle(style);
}
