import type { Attachment } from "svelte/attachments";
import { pathData, type Shape, type Slot } from "./animation.ts";

const SVG = "http://www.w3.org/2000/svg";
// Every shape is drawn in its spec's own box.
const BOX = "0 0 100 100";

// A shape is written through the DOM alone, as attributes from its typed fields and a text as text: no markup is
// parsed, and nothing names an address or a style. A tone is a class, whose colour the look's sheet owns.
function drawn(shape: Shape, slots: Readonly<Record<Slot, string>>): SVGElement {
    const element = document.createElementNS(SVG, shape.kind);
    element.setAttribute("class", `fill-${shape.fill} stroke-${shape.stroke}`);
    element.setAttribute("stroke-width", String(shape.width));
    if (shape.dash !== null)
        element.setAttribute("stroke-dasharray", `${String(shape.dash.on)} ${String(shape.dash.off)}`);
    if (shape.kind === "path") {
        element.setAttribute("d", pathData(shape.commands));
    } else if (shape.kind === "circle") {
        element.setAttribute("cx", String(shape.cx));
        element.setAttribute("cy", String(shape.cy));
        element.setAttribute("r", String(shape.r));
    } else {
        element.setAttribute("x", String(shape.x));
        element.setAttribute("y", String(shape.y));
        element.setAttribute("font-size", String(shape.size));
        element.setAttribute("text-anchor", "middle");
        element.textContent = slots[shape.slot];
    }
    return element;
}

/** Draws `shapes` into the svg it is attached to, each slot filled with its text; the one drawing of a spec's shapes. */
export function shapesDrawn(
    shapes: readonly Shape[],
    slots: Readonly<Record<Slot, string>>,
): Attachment<SVGSVGElement> {
    return (svg) => {
        svg.setAttribute("viewBox", BOX);
        svg.replaceChildren(...shapes.map((shape) => drawn(shape, slots)));
    };
}
