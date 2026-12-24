// @vitest-environment jsdom
// A look holds components, and coverage measures the browser's compile of them: the server's compile, which a node
// environment loads, adds lines that only a server render runs.
import { describe, expect, it } from "vitest";
import { TABLE_STYLES } from "#lib/looks/registry.ts";
import { DEFAULT_TABLE_STYLE } from "#lib/wire.ts";
import { showTableStyle, tableStyle } from "./tableStyle.svelte.ts";

describe("the style the page shows", () => {
    it.each(["unheard-of", "constructor", null])("is the default after the style %s is shown", (style) => {
        showTableStyle(style);

        expect(tableStyle()).toBe(DEFAULT_TABLE_STYLE);
    });

    it.each(TABLE_STYLES)("is the style %s as given", (style) => {
        showTableStyle(style);

        expect(tableStyle()).toBe(style);
    });
});
