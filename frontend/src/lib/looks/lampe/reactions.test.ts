import { describe, expect, it } from "vitest";
import { reactions } from "./reactions.ts";

describe("lampe's built-in animations", () => {
    it.each(Object.entries(reactions))("are plain data: %s", (_, spec) => {
        expect(JSON.parse(JSON.stringify(spec))).toEqual(spec);
    });
});
