import { DEFAULT_TABLE_STYLE, type StyleId } from "#lib/table/scene.ts";
import klassik from "./klassik/entry.ts";
import lampe from "./lampe/entry.ts";
import type { LookEntry, SurfaceLook } from "./look.ts";
import strandbar from "./strandbar/entry.ts";

const LOOKS = { klassik, strandbar } as const satisfies Record<StyleId, LookEntry>;
type KnownStyle = keyof typeof LOOKS;

function isKnown(style: StyleId): style is KnownStyle {
    return Object.hasOwn(LOOKS, style);
}

// The wire's default and the registry's looks are two owners that must agree.
const wireDefault: StyleId = DEFAULT_TABLE_STYLE;
if (!isKnown(wireDefault)) {
    throw new Error(`The default table style ${wireDefault} is no look of the registry.`);
}

/** The styles the registry draws, in the order a person is offered them. */
export const TABLE_STYLES: readonly StyleId[] = Object.keys(LOOKS);

/** The style a table is drawn in: the one the registry knows, else the default. */
export function knownStyle(style: StyleId | null): KnownStyle {
    return style !== null && isKnown(style) ? style : DEFAULT_TABLE_STYLE;
}

/** The look a table of this style is drawn in. */
export function lookOf(style: StyleId | null): LookEntry {
    return LOOKS[knownStyle(style)];
}

/** The look under construction, which a device shows in place of today's surface once its person turned it on. */
export const lookUnderConstruction: SurfaceLook = lampe;
