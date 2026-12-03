import { knownStyle } from "#lib/looks/registry.ts";

// The style of the table the page shows: the streamed table sets it and every part that draws the look reads it.
let current = $state<string>(knownStyle(null));

export function tableStyle(): string {
    return current;
}

/** A table that has ended carries no style, and a style the registry does not know is none: the page draws the default. */
export function showTableStyle(style: string | null): void {
    current = knownStyle(style);
}
