import { DEFAULT_TABLE_STYLE } from "#lib/table/scene.ts";
import lampe from "./lampe/entry.ts";
import type { LookEntry, SurfaceLook } from "./look.ts";

/** What a look announces in its directory's `manifest.json`: the style it draws and the objects of the table it draws. */
export interface LookManifest {
    readonly style: string;
    readonly objects: readonly string[];
}

// The directory of a glob's path, `./klassik/manifest.json` being `klassik`.
const directoryOf = (path: string): string => path.slice(2, path.lastIndexOf("/"));

/**
 * Pairs each manifest with the entry of its directory, by the paths a glob over the looks gives. A directory with an
 * entry and no manifest is no table style's look and stays out. A manifest with no entry, a style two manifests name or
 * a furnishing whose object its manifest lacks breaks the build; a manifest object with no furnishing, as the coaster,
 * is drawn by the table itself.
 */
export function pairLooks(
    manifests: Readonly<Record<string, LookManifest>>,
    entries: Readonly<Record<string, LookEntry>>,
): readonly { readonly manifest: LookManifest; readonly entry: LookEntry }[] {
    const entryOf = new Map(Object.entries(entries).map(([path, entry]) => [directoryOf(path), entry]));
    const styles = new Set<string>();
    return Object.entries(manifests).map(([path, manifest]) => {
        const directory = directoryOf(path);
        const entry = entryOf.get(directory);
        if (entry === undefined) throw new Error(`The look ${directory} has a manifest and no entry.`);
        if (styles.has(manifest.style)) throw new Error(`The style ${manifest.style} is named by two looks.`);
        styles.add(manifest.style);
        for (const { object } of entry.furniture) {
            if (!manifest.objects.includes(object)) {
                throw new Error(`The look ${directory} furnishes ${object}, which its manifest does not announce.`);
            }
        }
        return { manifest, entry };
    });
}

// The entry glob also finds the look under construction, which has no manifest and which the pairing never reads.
const looks = pairLooks(
    import.meta.glob<LookManifest>("./*/manifest.json", { eager: true, import: "default" }),
    import.meta.glob<LookEntry>("./*/entry.ts", { eager: true, import: "default" }),
);
const LOOKS: ReadonlyMap<string, LookEntry> = new Map(looks.map(({ manifest, entry }) => [manifest.style, entry]));

// The wire's default and the registry's looks are two owners that must agree.
const registeredDefault = LOOKS.get(DEFAULT_TABLE_STYLE);
if (registeredDefault === undefined) {
    throw new Error(`The default table style ${DEFAULT_TABLE_STYLE} is no look of the registry.`);
}
const defaultLook: LookEntry = registeredDefault;

/** The styles the registry draws, in the order a person is offered them. */
export const TABLE_STYLES: readonly string[] = [...LOOKS.keys()];

/** The manifests of the looks the registry draws, in the order of their styles, which the build writes for the server. */
export const LOOK_MANIFESTS: readonly LookManifest[] = looks.map(({ manifest }) => manifest);

/** The style and the look a table of this style is drawn in: the ones the registry knows, else the default's. */
function resolved(style: string | null): { style: string; entry: LookEntry } {
    const entry = style === null ? undefined : LOOKS.get(style);
    return style === null || entry === undefined
        ? { style: DEFAULT_TABLE_STYLE, entry: defaultLook }
        : { style, entry };
}

/** The style a table is drawn in: the one the registry knows, else the default. */
export function knownStyle(style: string | null): string {
    return resolved(style).style;
}

/** The look a table of this style is drawn in. */
export function lookOf(style: string | null): LookEntry {
    return resolved(style).entry;
}

/** The look under construction, which a device shows in place of today's surface once its person turned it on. */
export const lookUnderConstruction: SurfaceLook = lampe;
