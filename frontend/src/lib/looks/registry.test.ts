import { afterEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_TABLE_STYLE } from "#lib/table/scene.ts";
import { knownStyle, lookOf, TABLE_STYLES } from "./registry.ts";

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

    it("is not found when the wire's default names none of the registry's looks", async () => {
        vi.resetModules();
        vi.doMock("#lib/wire.ts", async (importOriginal) => ({
            ...(await importOriginal<typeof import("#lib/wire.ts")>()),
            DEFAULT_TABLE_STYLE: "unheard-of",
        }));

        await expect(import("./registry.ts")).rejects.toThrow("unheard-of");
    });
});
