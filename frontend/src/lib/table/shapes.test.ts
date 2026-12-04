// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import type { Shape } from "./animation.ts";
import { shapesDrawn } from "./shapes.ts";

const LOOK = { fill: "paper", stroke: "ink", width: 2, dash: null } as const;
const SHAPES: Shape[] = [
    { kind: "path", commands: [{ command: "M", x: 1, y: 2 }, { command: "Z" }], ...LOOK },
    { kind: "circle", cx: 50, cy: 40, r: 30, ...LOOK, dash: { on: 3, off: 5 } },
    { kind: "text", x: 50, y: 60, size: 12, slot: "word", ...LOOK },
];

function drawn(shapes: Shape[], word = "Feuer"): SVGSVGElement {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    shapesDrawn(shapes, { word })(svg);
    return svg;
}

describe("the shapes of a spec", () => {
    it("are drawn in their box, each by its kind and in its tones as classes", () => {
        const svg = drawn(SHAPES);

        expect(svg.getAttribute("viewBox")).toBe("0 0 100 100");
        expect([...svg.children].map((shape) => shape.tagName)).toEqual(["path", "circle", "text"]);
        expect(svg.children[0]?.getAttribute("class")).toBe("fill-paper stroke-ink");
        expect(svg.children[0]?.getAttribute("stroke-width")).toBe("2");
    });

    it("write a path's commands, a circle's numbers and a dash only where the shape has one", () => {
        const [path, circle] = [...drawn(SHAPES).children];

        expect(path?.getAttribute("d")).toBe("M1 2Z");
        expect(path?.hasAttribute("stroke-dasharray")).toBe(false);
        expect([circle?.getAttribute("cx"), circle?.getAttribute("cy"), circle?.getAttribute("r")]).toEqual([
            "50",
            "40",
            "30",
        ]);
        expect(circle?.getAttribute("stroke-dasharray")).toBe("3 5");
    });

    it("set a text as text, so markup in the slot's word stays text", () => {
        const text = drawn(SHAPES, "<b>Feuer</b>").children[2];

        expect(text?.textContent).toBe("<b>Feuer</b>");
        expect(text?.children).toHaveLength(0);
    });

    it("replace what the svg held before", () => {
        const svg = drawn(SHAPES);

        shapesDrawn(SHAPES.slice(0, 1), { word: "" })(svg);

        expect(svg.children).toHaveLength(1);
    });
});
