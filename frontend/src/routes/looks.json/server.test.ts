import { afterEach, describe, expect, it, vi } from "vitest";

describe("the looks the build announces to the server", () => {
    afterEach(() => {
        vi.doUnmock("#lib/looks/registry.ts");
        vi.resetModules();
    });

    it("answers each manifest of the registry with its style and its objects and no other key", async () => {
        vi.resetModules();
        vi.doMock("#lib/looks/registry.ts", () => ({
            LOOK_MANIFESTS: [
                { style: "first", objects: ["a", "b"], names: { a: "an" } },
                { style: "second", objects: [], sounds: [] },
            ],
        }));
        const { GET } = await import("./+server.ts");

        const answer = await GET({} as Parameters<typeof GET>[0]);

        expect(await answer.json()).toEqual([
            { style: "first", objects: ["a", "b"] },
            { style: "second", objects: [] },
        ]);
    });
});
