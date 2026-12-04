// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import type { KitWords } from "overnightworks-design";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import TableMenu from "#lib/table/TableMenu.svelte";
import { words } from "#lib/words.ts";

describe("the menu of the lamp look", () => {
    let mounted: ReturnType<typeof mount> | undefined;
    let stood = 0;
    let copied = 0;

    beforeEach(() => {
        stood = 0;
        copied = 0;
        // jsdom draws no modal dialog: the sheet only has to be told to open.
        HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement): void {
            this.setAttribute("open", "");
        };
        mounted = mount(TableMenu, {
            target: document.body,
            props: {
                table: {
                    seated: true,
                    handRuns: false,
                    rules: [{ id: "points", name: "Laufende Punkte", settings: ["aus den Stichen"] }],
                    game: {
                        shorten: false,
                        playOpen: false,
                        giveUp: false,
                        abort: false,
                        endSeries: false,
                        busy: false,
                        version: 1,
                    },
                    onstand: () => {
                        stood += 1;
                    },
                    oncopy: () => {
                        copied += 1;
                    },
                    onshorten: () => undefined,
                    onplayopen: () => undefined,
                    ongiveup: () => undefined,
                    onabort: () => undefined,
                    onendseries: () => undefined,
                },
                kitWords: {} as KitWords,
            },
        });
        flushSync();
        (document.querySelector("button.menu-key") as HTMLButtonElement).click();
        flushSync();
    });

    afterEach(async () => {
        vi.unstubAllGlobals();
        Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
    });

    it("stands the person up and closes its panel on the tap of the stand-up row when no hand runs", () => {
        (document.querySelector(".row.stand") as HTMLButtonElement).click();
        flushSync();

        expect([stood, document.querySelector(".menu-panel")]).toEqual([1, null]);
    });

    it("closes its panel on a press outside of it", () => {
        document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
        flushSync();

        expect(document.querySelector(".menu-panel")).toBeNull();
    });

    it("copies the link and closes its panel on the tap of the link row", () => {
        (document.querySelector(".row.link") as HTMLButtonElement).click();
        flushSync();

        expect([copied, document.querySelector(".menu-panel")]).toEqual([1, null]);
    });

    it("opens the rules on the tap of the rules row and hands the focus back to its key when they close", () => {
        (document.querySelector(".row.rules") as HTMLButtonElement).click();
        flushSync();
        const sheet = document.querySelector("dialog.rules-sheet") as HTMLDialogElement;
        expect([sheet.open, sheet.textContent]).toEqual([true, expect.stringContaining("Laufende Punkte") as string]);

        sheet.dispatchEvent(new Event("close"));
        flushSync();

        expect(document.activeElement).toBe(document.querySelector("button.menu-key"));
    });

    it("opens the account in a panel of its own on the tap of the account row, and closes it on a press outside", () => {
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}")));
        (document.querySelector(".row.account") as HTMLButtonElement).click();
        flushSync();
        const panel = document.querySelector(".account-panel");
        expect([panel?.getAttribute("aria-label"), document.querySelector(".menu-panel:not(.account-panel)")]).toEqual([
            words["account.title"],
            null,
        ]);

        document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
        flushSync();

        expect(document.querySelector(".account-panel")).toBeNull();
    });
});

describe("the menu of a page without a running table", () => {
    it("offers the look switch and the account, and no row that needs a table", () => {
        const mounted = mount(TableMenu, { target: document.body, props: { table: null, kitWords: {} as KitWords } });
        flushSync();
        (document.querySelector("button.menu-key") as HTMLButtonElement).click();
        flushSync();

        expect(
            [...document.querySelectorAll(".menu-panel .row")].map((row) => row.className.replace("row ", "")),
        ).toEqual(["look-switch", "account"]);

        void unmount(mounted);
        document.body.replaceChildren();
    });
});

describe("the menu's row that proposes to end the series", () => {
    it("proposes the end and closes the panel on the second tap, and not on the first", () => {
        let proposed = 0;
        const mounted = mount(TableMenu, {
            target: document.body,
            props: {
                table: {
                    seated: true,
                    handRuns: false,
                    rules: [],
                    game: {
                        shorten: false,
                        playOpen: false,
                        giveUp: false,
                        abort: false,
                        endSeries: true,
                        busy: false,
                        version: 1,
                    },
                    onstand: () => undefined,
                    oncopy: () => undefined,
                    onshorten: () => undefined,
                    onplayopen: () => undefined,
                    ongiveup: () => undefined,
                    onabort: () => undefined,
                    onendseries: () => {
                        proposed += 1;
                    },
                },
                kitWords: {} as KitWords,
            },
        });
        flushSync();
        (document.querySelector("button.menu-key") as HTMLButtonElement).click();
        flushSync();
        const row = document.querySelector(".row.end-series") as HTMLButtonElement;

        row.click();
        flushSync();
        const afterFirstTap = [proposed, row.textContent.includes(words["table.endSeriesSure"])];
        row.click();
        flushSync();

        expect([afterFirstTap, proposed, document.querySelector(".menu-panel")]).toEqual([[0, true], 1, null]);

        void unmount(mounted);
        document.body.replaceChildren();
    });
});
