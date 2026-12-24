// @vitest-environment jsdom
// A look holds components, and coverage measures the browser's compile of them: the server's compile, which a node
// environment loads, adds lines that only a server render runs.
import { afterEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_TABLE_STYLE } from "#lib/table/scene.ts";
import type { LookEntry } from "./look.ts";
import { knownStyle, lookOf, pairLooks, TABLE_STYLES, type LookManifest } from "./registry.ts";

describe("the look a table is drawn in", () => {
    afterEach(() => {
        vi.doUnmock("#lib/wire.ts");
        vi.resetModules();
    });

    it.each(["unheard-of", "constructor", null])("is the default look for the style %s", (style) => {
        expect([knownStyle(style), lookOf(style)]).toEqual([DEFAULT_TABLE_STYLE, lookOf(DEFAULT_TABLE_STYLE)]);
    });

    it.each(TABLE_STYLES)("is the look of the style %s for that style", (style) => {
        expect(knownStyle(style)).toBe(style);
    });

    it("is a look of its own for every style the registry knows", () => {
        expect(new Set(TABLE_STYLES.map(lookOf)).size).toBe(TABLE_STYLES.length);
    });

    it("is not found when the wire's default names none of the registry's looks", async () => {
        vi.resetModules();
        vi.doMock("#lib/wire.ts", async (importOriginal) => ({
            ...(await importOriginal<typeof import("#lib/wire.ts")>()),
            DEFAULT_TABLE_STYLE: "unheard-of",
        }));

        await expect(import("./registry.ts")).rejects.toThrow("unheard-of");
    });
});

describe("the pairing of the manifests with the entries of the looks", () => {
    const piece = {} as LookEntry["furniture"][number]["Piece"];
    const entryFurnishing = (...objects: string[]): LookEntry => ({
        name: "table.styleKlassik",
        renderer: {} as LookEntry["renderer"],
        furniture: objects.map((object) => ({ object, Piece: piece })),
    });
    const manifestOf = (style: string, ...objects: string[]): LookManifest => ({ style, objects });

    it("pairs the manifest and the entry of one directory and leaves out a directory with no manifest", () => {
        const first = entryFurnishing("a");

        const paired = pairLooks(
            { "./one/manifest.json": manifestOf("first", "a", "b") },
            { "./one/entry.ts": first, "./two/entry.ts": entryFurnishing() },
        );

        expect(paired).toEqual([{ manifest: manifestOf("first", "a", "b"), entry: first }]);
    });

    it("admits a manifest object that no furnishing draws", () => {
        expect(() =>
            pairLooks({ "./one/manifest.json": manifestOf("first", "a") }, { "./one/entry.ts": entryFurnishing() }),
        ).not.toThrow();
    });

    it("throws for a manifest with no entry", () => {
        expect(() => pairLooks({ "./one/manifest.json": manifestOf("first") }, {})).toThrow("one");
    });

    it("throws for a furnishing whose object its manifest lacks", () => {
        expect(() =>
            pairLooks({ "./one/manifest.json": manifestOf("first", "a") }, { "./one/entry.ts": entryFurnishing("b") }),
        ).toThrow("b");
    });

    it("throws for a style that two manifests name", () => {
        expect(() =>
            pairLooks(
                { "./one/manifest.json": manifestOf("same"), "./two/manifest.json": manifestOf("same") },
                { "./one/entry.ts": entryFurnishing(), "./two/entry.ts": entryFurnishing() },
            ),
        ).toThrow("same");
    });
});
