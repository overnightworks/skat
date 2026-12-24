// What a drawn panel asks of the browser and jsdom lacks.
import { vi } from "vitest";

/** The sound panel watches its own size: the observer only has to stand. `vi.unstubAllGlobals` takes it away. */
export function stubResizeObserver(): void {
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe(): void {
                return undefined;
            }

            disconnect(): void {
                return undefined;
            }
        },
    );
}

/** jsdom draws no popover: the panel only has to be told to show. `forgetPopover` takes it away. */
export function stubPopover(): void {
    HTMLElement.prototype.showPopover = () => undefined;
}

export function forgetPopover(): void {
    Reflect.deleteProperty(HTMLElement.prototype, "showPopover");
}
