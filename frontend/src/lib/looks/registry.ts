import { DEFAULT_TABLE_STYLE } from "#lib/table/scene.ts";
import klassik from "./klassik/entry.ts";
import lampe from "./lampe/entry.ts";
import type { LookEntry, SurfaceLook } from "./look.ts";
import strandbar from "./strandbar/entry.ts";

const LOOKS = { klassik, strandbar } as const satisfies Record<string, LookEntry>;
type KnownStyle = keyof typeof LOOKS;

function isKnown(style: string): style is KnownStyle {
    return Object.hasOwn(LOOKS, style);
}

// The wire's default and the registry's looks are two owners that must agree.
const wireDefault: string = DEFAULT_TABLE_STYLE;
if (!isKnown(wireDefault)) {
    throw new Error(`The default table style ${wireDefault} is no look of the registry.`);
}

/** The styles the registry draws, in the order a person is offered them. */
export const TABLE_STYLES: readonly string[] = Object.keys(LOOKS);

/** The style a table is drawn in: the one the registry knows, else the default. */
export function knownStyle(style: string | null): KnownStyle {
    return style !== null && isKnown(style) ? style : DEFAULT_TABLE_STYLE;
}

/** The look a table of this style is drawn in. */
export function lookOf(style: string | null): LookEntry {
    return LOOKS[knownStyle(style)];
}

/** The look under construction, which a device shows in place of today's surface once its person turned it on. */
export const lookUnderConstruction: SurfaceLook = lampe;
