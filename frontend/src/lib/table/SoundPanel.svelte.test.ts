// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SoundPanel, { type SoundRow } from "#lib/table/SoundPanel.svelte";

let mounted: ReturnType<typeof mount> | undefined;
let asked: boolean[];

function draw(row: { on: boolean; held?: boolean; busy?: boolean; note?: string; failed?: boolean }): HTMLInputElement {
    const rows: SoundRow[] = [{ kind: "switch", label: "Row", change: (on: boolean) => asked.push(on), ...row }];
    mounted = mount(SoundPanel, { target: document.body, props: { title: "Panel", rows } });
    flushSync();
    return document.querySelector("input[role=switch]") as HTMLInputElement;
}

beforeEach(() => {
    asked = [];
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
});

afterEach(async () => {
    if (mounted !== undefined) await unmount(mounted);
    mounted = undefined;
    document.body.replaceChildren();
    vi.unstubAllGlobals();
});

describe("a switch of the sound panel", () => {
    it.each([false, true])("stands where its row says after a tap that changed nothing, from %s", (on) => {
        const box = draw({ on });

        box.click();

        expect(asked).toEqual([!on]);
        expect(box.checked).toBe(on);
    });

    it("passes no tap on while its row is held", () => {
        const box = draw({ on: false, held: true });

        box.click();

        expect(asked).toEqual([]);
        expect(box.checked).toBe(false);
    });

    it("keeps a held and busy switch in the keyboard's reach and says both", () => {
        const box = draw({ on: false, held: true, busy: true });

        box.focus();

        expect(box.disabled).toBe(false);
        expect(document.activeElement).toBe(box);
        expect(box.getAttribute("aria-disabled")).toBe("true");
        expect(box.getAttribute("aria-busy")).toBe("true");
    });

    it("announces its sentence outside the label and links the switch to it", () => {
        const box = draw({ on: false, note: "Why it is off" });

        const note = document.getElementById(box.getAttribute("aria-describedby") ?? "");

        expect(note?.textContent).toBe("Why it is off");
        expect(note?.getAttribute("role")).toBe("status");
        expect(note?.closest("label")).toBeNull();
    });
});
