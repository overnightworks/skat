// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, describe, expect, it } from "vitest";
import type { SummaryScene } from "#lib/table/scene.ts";
import Plaque from "./Plaque.svelte";

const BARE: SummaryScene = {
    name: "Kreuz",
    announcement: null,
    sign: null,
    declarer: null,
    stageBid: null,
    kontra: null,
    bock: null,
    ramsch: null,
    firstCardWait: null,
    waitsForSitter: null,
};

describe("the plaque the lampe look draws from the summary", () => {
    let mounted: ReturnType<typeof mount> | undefined;

    afterEach(async () => {
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
    });

    function show(summary: Partial<SummaryScene>): HTMLElement {
        mounted = mount(Plaque, { target: document.body, props: { summary: { ...BARE, ...summary } } });
        flushSync();
        return document.querySelector(".summary") as HTMLElement;
    }

    it("shows only the game's name when nothing else has been said", () => {
        const plaque = show({});

        expect([plaque.textContent.trim(), plaque.querySelectorAll("svg, p, small")]).toEqual([
            "Kreuz",
            expect.objectContaining({ length: 0 }),
        ]);
        expect(plaque.dataset.waiting).toBe("false");
    });

    it("shows the sign, the announcement, the declarer, the stage bid and the factors each in its own line", () => {
        const plaque = show({
            sign: "herz",
            announcement: "Hand",
            declarer: "Anna spielt bei 18",
            stageBid: "Bei 20",
            kontra: ["Kontra ", { marker: "factor", text: "x2" }],
            bock: ["Bock ", { marker: "factor", text: "x2" }],
        });

        expect(plaque.querySelector("svg.sign.herz use")?.getAttribute("href")).toBe("#suit-herz");
        expect(plaque.querySelector("small.announced")?.textContent).toBe("Hand");
        expect([...plaque.querySelectorAll("p")].map((line) => line.textContent.trim())).toEqual([
            "Anna spielt bei 18",
            "Bei 20",
            "Kontra x2",
            "Bock x2",
        ]);
        expect([...plaque.querySelectorAll("p b")].map((factor) => factor.textContent)).toEqual(["x2", "x2"]);
    });

    it.each([
        { name: "pushes with a factor", ramsch: { pushes: "2 geschoben", factor: "x2", acting: null }, lines: 1 },
        { name: "pushes without a factor", ramsch: { pushes: "2 geschoben", factor: null, acting: null }, lines: 1 },
        { name: "only who acts", ramsch: { pushes: null, factor: null, acting: "Anna schiebt" }, lines: 1 },
        {
            name: "pushes and who acts",
            ramsch: { pushes: "1 geschoben", factor: null, acting: "Anna schiebt" },
            lines: 2,
        },
    ])("shows a Ramsch with $name", ({ ramsch, lines }) => {
        const plaque = show({ name: "Ramsch", ramsch });

        expect(plaque.querySelectorAll("p")).toHaveLength(lines);
        expect(plaque.querySelectorAll("p b")).toHaveLength(ramsch.factor === null ? 0 : 1);
    });

    it.each([
        { name: "the first card's wait", changes: { firstCardWait: "Wartet auf Anna" } },
        { name: "the wait for a sitter", changes: { waitsForSitter: "Wartet auf eine Person" } },
    ])("marks the plaque as waiting and says $name", ({ changes }) => {
        const plaque = show(changes);

        expect([plaque.dataset.waiting, plaque.querySelector("p.wait")?.textContent]).toEqual([
            "true",
            Object.values(changes)[0],
        ]);
    });
});
