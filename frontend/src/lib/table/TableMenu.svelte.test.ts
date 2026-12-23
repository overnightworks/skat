// @vitest-environment jsdom
import { flushSync, mount, unmount } from "svelte";
import type { KitWords } from "overnightworks-design";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { agentsPanel, resetAgentsPanel } from "#lib/table/agentsPanel.svelte.ts";
import TableMenu from "#lib/table/TableMenu.svelte";
import { words } from "#lib/words.ts";

const TABLE_ID = "b".repeat(32);
const NO_AGENTS = {
    tableId: TABLE_ID,
    streamedVersion: null,
    seatedAgents: "",
    watchers: 0,
    shown: false,
    stopped: {},
};

// The server's answer to the agents' read: the control shown to the viewer or not.
function controlShown(shown: boolean): void {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ shown, full: false, rows: [] })));
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

describe("the menu of the lamp look", () => {
    let mounted: ReturnType<typeof mount> | undefined;
    let stood = 0;
    let copied = 0;

    beforeEach(() => {
        controlShown(false);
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
                    framed: false,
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
                    agents: NO_AGENTS,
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
        controlShown(false);
        let proposed = 0;
        const mounted = mount(TableMenu, {
            target: document.body,
            props: {
                table: {
                    seated: true,
                    framed: false,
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
                    agents: NO_AGENTS,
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

describe("the menu's agents row", () => {
    let mounted: ReturnType<typeof mount> | undefined;

    const rows = {
        seated: true,
        framed: false,
        handRuns: false,
        rules: [],
        game: {
            shorten: false,
            playOpen: false,
            giveUp: false,
            abort: false,
            endSeries: false,
            busy: false,
            version: 1,
        },
        agents: { ...NO_AGENTS, streamedVersion: 1 },
        onstand: () => undefined,
        oncopy: () => undefined,
        onshorten: () => undefined,
        onplayopen: () => undefined,
        ongiveup: () => undefined,
        onabort: () => undefined,
        onendseries: () => undefined,
    };

    // jsdom draws no popover: the panel only has to be told to show.
    beforeEach(() => {
        HTMLElement.prototype.showPopover = () => undefined;
    });

    async function openMenuWhenTheServerAnswers(shown: boolean): Promise<void> {
        controlShown(shown);
        const table = { ...rows, agents: { ...rows.agents, shown } };
        mounted = mount(TableMenu, { target: document.body, props: { table, kitWords: {} as KitWords } });
        await settle();
        (document.querySelector("button.menu-key") as HTMLButtonElement).click();
        flushSync();
    }

    afterEach(async () => {
        vi.unstubAllGlobals();
        Reflect.deleteProperty(HTMLElement.prototype, "showPopover");
        if (mounted !== undefined) await unmount(mounted);
        mounted = undefined;
        document.body.replaceChildren();
        resetAgentsPanel();
    });

    it("stands while the server shows the control to the viewer", async () => {
        await openMenuWhenTheServerAnswers(true);

        expect(document.querySelector(".menu-panel .row.agents")?.textContent).toContain(words["table.agents"]);
    });

    it("stands no row while the server does not show the control", async () => {
        await openMenuWhenTheServerAnswers(false);

        expect(document.querySelector(".menu-panel .row.agents")).toBeNull();
    });

    it("opens the agents panel on the tap of the row and closes the menu", async () => {
        await openMenuWhenTheServerAnswers(true);

        (document.querySelector(".row.agents") as HTMLButtonElement).click();
        flushSync();

        expect([agentsPanel.open, document.querySelector(".menu-panel")]).toEqual([true, null]);
    });

    it("leaves no agents panel open and no control shown when its table goes away", async () => {
        await openMenuWhenTheServerAnswers(true);
        (document.querySelector(".row.agents") as HTMLButtonElement).click();
        flushSync();
        agentsPanel.shown = true;

        await unmount(mounted as ReturnType<typeof mount>);
        mounted = undefined;

        expect([agentsPanel.open, agentsPanel.shown]).toEqual([false, false]);
    });
});
