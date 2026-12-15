import { afterEach, describe, expect, inject, it, vi } from "vitest";
import { page as screen, userEvent } from "vitest/browser";
import { openTable, type Viewport } from "../../../../testing/mountTable.ts";
import type { Transcript } from "../../../../testing/wirePlayer.ts";
import { listFormat, words } from "#lib/words.ts";

// The page opens on the table the backend recorded for one viewer; each case names the viewer's role and the scenario.
const WIDTHS: [string, Viewport][] = [
    ["360", { width: 360, height: 740 }],
    ["390", { width: 390, height: 844 }],
    ["1280", { width: 1280, height: 800 }],
];
// The armed key's time, from the ruled sentence.
const THREE_SECONDS_MILLISECONDS = 3000;
const NOTICE_MILLISECONDS = 4000;
const SEATED = ["declarer", "forehand", "rearhand"];
const EVERYONE = [...SEATED, "watcher"];
const DESKTOP: Viewport = { width: 1280, height: 800 };

function transcriptOf(scenario: string, role: string): Transcript {
    const found = inject("transcripts").find((each) => each.scenario === scenario && each.role === role);
    if (found === undefined) throw new Error(`the backend recorded no ${scenario} for the ${role}`);
    return found;
}

let closeTable = (): void => {};
afterEach(() => {
    closeTable();
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

async function viewing(scenario: string, role: string, viewport: Viewport) {
    const transcript = transcriptOf(scenario, role);
    const table = await openTable(transcript, viewport);
    closeTable = table.close;
    return { ...table, people: transcript.people, transcript };
}

type Tap = () => Promise<void>;

/** The page lives through the scenario's stages; at each, the role's own tap, if the stage names one, is made. */
async function lived(scenario: string, role: string, viewport: Viewport, taps: Partial<Record<string, Tap>>[]) {
    const table = await viewing(scenario, role, viewport);
    for (const stage of taps) {
        await table.player.advance();
        await stage[role]?.();
    }
    return table;
}

const key = (name: string) => screen.getByRole("button", { name, exact: true });
const crosses = () => screen.getByTitle(words["table.saidNo"], { exact: true });
const unanswered = () => screen.getByTitle(words["table.noAnswerYet"], { exact: true });
// The plaque's words sit beside an aria-hidden face, which an exact text search does not see through.
const plaque = (text: string) => screen.getByText(new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
const wantsToGiveUp = (name: string) => words["table.wantsToGiveUp"]({ name });
const waitingFor = (names: string[]) => words["table.waitingFor"]({ names: listFormat.format(names) });
const resultCard = () =>
    screen.getByRole("main", { name: words["table.landmark"] }).getByRole("region", { name: words["result.cardName"] });
const ownCards = () => screen.getByRole("list", { name: words["play.handName"] }).getByRole("listitem");
const notice = (text: string) => screen.getByRole("status").filter({ hasText: text });
const playingOn = (names: string[]) => words["table.playingOn"]({ names: listFormat.format(names) }).trim();
const answerWith =
    (name: string): Tap =>
    () =>
        key(name).click();
const giveUpTwice: Tap = async () => {
    await tapMenuRow(words["table.giveUp"]);
    await tapMenuRow(words["table.giveUpSure"]);
};
// What the page holds in its DOM that a role locator cannot name: the plaque of the request and the stamp's author.
const noRequest = () => expect.poll(() => document.querySelector(".plaque.ask")).toBeNull();
const stampAuthor = () => document.querySelector(".stamp .by")?.textContent;
// A word made of marked parts, as the page prints it.
const sentence = (parts: readonly (string | { readonly text: string })[]) =>
    parts.map((part) => (typeof part === "string" ? part : part.text)).join("");
const failureNote = () => screen.getByRole("status").filter({ hasText: words["table.commandFailed"] });

const menu = () =>
    screen.getByRole("main", { name: words["table.landmark"] }).getByRole("dialog", { name: words["table.menu"] });
const menuRow = (row: string) => menu().getByRole("button", { name: row, exact: true });

async function openMenu(): Promise<void> {
    if (menu().query() === null)
        await screen
            .getByRole("main", { name: words["table.landmark"] })
            .getByRole("button", { name: words["table.menu"] })
            .click();
}

// The menu is open again for a person who looks for a row after a tap elsewhere has closed it.
async function rowOfTheOpenMenu(row: string) {
    await openMenu();
    return menuRow(row);
}

async function tapMenuRow(row: string): Promise<void> {
    await openMenu();
    await menuRow(row).click();
}

describe.each(WIDTHS)("at the width %s", (_width, viewport) => {
    it.each(["forehand", "rearhand"])("a request shows the %s opponent its asker and the two answers", async (role) => {
        const { player, people } = await viewing("a-no", role, viewport);
        await expect.element(plaque(wantsToGiveUp(people.declarer ?? ""))).toBeVisible();
        await expect.element(key(words["table.accept"])).toBeVisible();
        await expect.element(key(words["table.playOn"])).toBeVisible();
        await expect.element(crosses()).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a request shows the watcher its asker and no answer", async () => {
        const { player, people } = await viewing("a-no", "watcher", viewport);
        await expect.element(plaque(wantsToGiveUp(people.declarer ?? ""))).toBeVisible();
        await expect.element(key(words["table.accept"])).not.toBeInTheDocument();
        await expect.element(key(words["table.playOn"])).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a request shows the declarer who has not answered and no answer to give", async () => {
        const { player, people } = await viewing("a-no", "declarer", viewport);
        await expect.element(plaque(waitingFor([people.rearhand ?? "", people.forehand ?? ""]))).toBeVisible();
        await expect.element(unanswered()).toHaveLength(2);
        await expect.element(key(words["table.accept"])).not.toBeInTheDocument();
        await expect.element(key(words["table.playOn"])).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a no puts a cross on its chair for the one who said it and leaves him only the yes", async () => {
        const { player } = await lived("a-no", "forehand", viewport, [{ forehand: answerWith(words["table.playOn"]) }]);
        await expect.element(crosses()).toHaveLength(1);
        await expect.element(key(words["table.accept"])).toBeVisible();
        await expect.element(key(words["table.playOn"])).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a no puts a cross on its chair for the other opponent, who keeps both answers", async () => {
        const { player } = await lived("a-no", "rearhand", viewport, [{}]);
        await expect.element(crosses()).toHaveLength(1);
        await expect.element(key(words["table.playOn"])).toBeVisible();
        expect(player.unexpected).toEqual([]);
    });

    it("a no puts a cross on its chair for the declarer, who waits for the other opponent only", async () => {
        const { player, people } = await lived("a-no", "declarer", viewport, [{}]);
        await expect.element(crosses()).toHaveLength(1);
        await expect.element(plaque(waitingFor([people.rearhand ?? ""]))).toBeVisible();
        await expect.element(unanswered()).toHaveLength(1);
        expect(player.unexpected).toEqual([]);
    });

    it.each(["one-who-said-no", "other"])("a yes after a no from the %s ends the game on every page", async (who) => {
        const scenario = `a-yes-after-a-no-from-the-${who === "other" ? "other" : "one-who-said-no"}`;
        const answering = who === "other" ? "rearhand" : "forehand";
        for (const role of EVERYONE) {
            const { player, people } = await lived(scenario, role, viewport, [
                { forehand: answerWith(words["table.playOn"]) },
                { [answering]: answerWith(words["table.accept"]) },
            ]);
            await expect.element(resultCard()).toBeVisible();
            await expect.element(resultCard().getByText(words["result.givenUp"])).toBeVisible();
            await expect.poll(stampAuthor).toBe(people.declarer?.[0]);
            await noRequest();
            await expect.element(notice(playingOn([]))).not.toBeInTheDocument();
            expect(player.unexpected).toEqual([]);
            closeTable();
        }
    });

    it.each(EVERYONE)("two nos show the %s one notice that names both until the notice time is over", async (role) => {
        vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
        const { player, people } = await lived("two-nos", role, viewport, [
            { forehand: answerWith(words["table.playOn"]) },
            { rearhand: answerWith(words["table.playOn"]) },
        ]);
        await expect.element(notice(playingOn([people.rearhand ?? "", people.forehand ?? ""]))).toBeVisible();
        await noRequest();
        await expect.element(crosses()).not.toBeInTheDocument();
        await vi.advanceTimersByTimeAsync(NOTICE_MILLISECONDS);
        await expect.element(notice(playingOn([people.rearhand ?? "", people.forehand ?? ""]))).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a reload after the second no shows no notice and the game again", async () => {
        const { player } = await viewing("after-two-nos", "forehand", viewport);
        await expect.element(screen.getByRole("list", { name: words["play.handName"] })).toBeVisible();
        await noRequest();
        await expect.element(crosses()).not.toBeInTheDocument();
        await expect.element(notice(playingOn([]))).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it.each(["forehand", "rearhand"])(
        "a chair that changes hands after the first no shows the %s no refusal",
        async (role) => {
            const { player, people } = await lived("a-chair-changes-hands", role, viewport, [
                { forehand: answerWith(words["table.playOn"]) },
                {},
            ]);
            await expect.element(notice(words["table.standUpNotice"]({ name: people.declarer ?? "" }))).toBeVisible();
            await expect.element(notice(playingOn([]))).not.toBeInTheDocument();
            expect(player.unexpected).toEqual([]);
        },
    );

    it.each(EVERYONE)("a card after a no takes the request back for the %s", async (role) => {
        const { player } = await lived("a-card-after-a-no", role, viewport, [
            { forehand: answerWith(words["table.playOn"]) },
            {},
        ]);
        await noRequest();
        await expect.element(crosses()).not.toBeInTheDocument();
        await expect.element(notice(playingOn([]))).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it.each(EVERYONE)("a request with a no that is read again shows the %s the request as it stands", async (role) => {
        const { player, people } = await viewing("request-with-a-no", role, viewport);
        await expect.element(crosses()).toHaveLength(1);
        if (role === "forehand") {
            await expect.element(key(words["table.accept"])).toBeVisible();
            await expect.element(key(words["table.playOn"])).not.toBeInTheDocument();
        } else if (role === "rearhand") {
            await expect.element(key(words["table.playOn"])).toBeVisible();
        } else if (role === "watcher") {
            await expect.element(plaque(wantsToGiveUp(people.declarer ?? ""))).toBeVisible();
            await expect.element(key(words["table.accept"])).not.toBeInTheDocument();
        } else {
            await expect.element(plaque(waitingFor([people.rearhand ?? ""]))).toBeVisible();
        }
        expect(player.unexpected).toEqual([]);
    });

    it("an answer to a request a card took back shows the failure and ends nothing", async () => {
        const { player } = await lived("a-card-took-the-request-back", "rearhand", viewport, [
            { rearhand: answerWith(words["table.accept"]) },
        ]);
        await expect.element(failureNote()).toBeVisible();
        await noRequest();
        await expect.element(resultCard()).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it.each(["rearhand", "declarer"])("an opponent's give-up shows %s what he may answer", async (role) => {
        const { player, people } = await viewing("opponent-asks", role, viewport);
        await expect.element(plaque(wantsToGiveUp(people.forehand ?? ""))).toBeVisible();
        if (role === "rearhand") {
            await expect.element(key(words["table.accept"])).toBeVisible();
            await expect.element(key(words["table.playOn"])).toBeVisible();
        } else {
            await expect.element(key(words["table.accept"])).not.toBeInTheDocument();
            await expect.element(key(words["table.playOn"])).not.toBeInTheDocument();
        }
        expect(player.unexpected).toEqual([]);
    });

    it.each(EVERYONE)(
        "the partner's yes ends the game for the %s with the result and no request and no card",
        async (role) => {
            const { player } = await lived("partner-agrees", role, viewport, [
                { rearhand: answerWith(words["table.accept"]) },
            ]);
            await expect.element(resultCard()).toBeVisible();
            if (role !== "watcher")
                await expect
                    .element(resultCard().getByRole("button", { name: words["table.weiter"], exact: true }))
                    .toBeVisible();
            await noRequest();
            await expect.element(ownCards()).not.toBeInTheDocument();
            expect(player.unexpected).toEqual([]);
        },
    );

    it.each(EVERYONE)("the partner's no keeps the game going for the %s", async (role) => {
        const { player } = await lived("partner-declines", role, viewport, [
            { rearhand: answerWith(words["table.playOn"]) },
        ]);
        await noRequest();
        await expect.element(resultCard()).not.toBeInTheDocument();
        if (role === "rearhand") await expect.element(ownCards().first()).toBeVisible();
        expect(player.unexpected).toEqual([]);
    });

    it.each(SEATED)("the menu of the %s holds its rows", async (role) => {
        const { player } = await viewing("declarer-asks", role, viewport);
        await openMenu();
        const rows = [
            words["table.giveUp"],
            words["table.standUp"],
            role === "declarer" ? words["table.shorten"] : words["table.playOpen"],
        ];
        for (const row of rows) await expect.element(menuRow(row)).toBeVisible();
        await userEvent.keyboard("{Escape}");
        for (const row of rows) await expect.element(menuRow(row)).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("the menu of the watcher holds no give-up row", async () => {
        await viewing("declarer-asks", "watcher", viewport);
        await openMenu();
        await expect.element(menuRow(words["table.giveUp"])).not.toBeInTheDocument();
    });

    it("the declarer's second tap with fewer cards asks the opponents with the request plaque", async () => {
        const { player, people } = await lived("declarer-asks", "declarer", viewport, [{ declarer: giveUpTwice }]);
        await expect.element(plaque(waitingFor([people.rearhand ?? "", people.forehand ?? ""]))).toBeVisible();
        await expect.element(resultCard()).not.toBeInTheDocument();
        expect(player.requests.filter((sent) => sent.method === "POST")).toHaveLength(1);
        expect(player.unexpected).toEqual([]);
    });

    it("the armed key runs out after three seconds and sends nothing", async () => {
        vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
        const { player } = await viewing("declarer-asks", "declarer", viewport);
        await tapMenuRow(words["table.giveUp"]);
        await expect.element(menuRow(words["table.giveUpSure"])).toBeVisible();
        await vi.advanceTimersByTimeAsync(THREE_SECONDS_MILLISECONDS);
        await expect.element(menuRow(words["table.giveUp"])).toBeVisible();
        expect(player.requests.filter((sent) => sent.method === "POST")).toEqual([]);
    });

    it("a tap elsewhere puts the armed key back", async () => {
        await viewing("declarer-asks", "declarer", viewport);
        await tapMenuRow(words["table.giveUp"]);
        await userEvent.click(screen.getByRole("heading", { level: 2 }));
        await expect.element(await rowOfTheOpenMenu(words["table.giveUp"])).toBeVisible();
    });

    it("a newer version puts the armed key back", async () => {
        const { player } = await viewing("a-card-played", "declarer", viewport);
        await tapMenuRow(words["table.giveUp"]);
        await expect.element(menuRow(words["table.giveUpSure"])).toBeVisible();
        await player.advance();
        await expect.element(menuRow(words["table.giveUp"])).toBeVisible();
    });

    it.each(["ten-cards", "nine-cards"])(
        "the declarer's second tap with %s ends the game at once on every page",
        async (scenario) => {
            for (const role of EVERYONE) {
                const { player, people } = await lived(scenario, role, viewport, [{ declarer: giveUpTwice }]);
                await expect.element(resultCard()).toBeVisible();
                await noRequest();
                await expect.poll(stampAuthor).toBe(people.declarer?.[0]);
                expect(player.unexpected).toEqual([]);
                closeTable();
            }
        },
    );

    it("an opponent's second tap ends the game at once for his side on every page", async () => {
        for (const role of EVERYONE) {
            const { player, people } = await lived("opponent-gives-up-at-once", role, viewport, [
                { forehand: giveUpTwice },
            ]);
            await expect.element(resultCard()).toBeVisible();
            await noRequest();
            await expect.poll(stampAuthor).toBe(people.forehand?.[0]);
            expect(player.unexpected).toEqual([]);
            closeTable();
        }
    });

    it("a tap while the request of the other side stands is refused and shows the failure note", async () => {
        const { player, people } = await lived("opponent-taps-while-the-request-stands", "forehand", viewport, [
            { forehand: giveUpTwice },
        ]);
        await expect.element(failureNote()).toBeVisible();
        await expect.element(await rowOfTheOpenMenu(words["table.giveUp"])).toBeEnabled();
        await expect.element(plaque(wantsToGiveUp(people.declarer ?? ""))).toBeVisible();
        expect(player.unexpected).toEqual([]);
    });

    it.each([
        ["gives-up", words["table.giveUp"], giveUpTwice, true],
        // The table that corrects the page takes the shorten row away while the opponent's request stands.
        ["shortens", words["table.shorten"], () => tapMenuRow(words["table.shorten"]), false],
    ])(
        "a declarer who %s on a page that missed the opponent's request is refused, sees the failure note and gets the key again",
        async (verb, row, tap, keyReturns) => {
            const { player } = await lived(`declarer-${verb}-after-the-opponent-asked`, "declarer", viewport, [
                { declarer: tap },
            ]);
            await expect.element(failureNote()).toBeVisible();
            if (keyReturns) await expect.element(await rowOfTheOpenMenu(row)).toBeEnabled();
            await expect.element(resultCard()).not.toBeInTheDocument();
            expect(player.unexpected).toEqual([]);
        },
    );

    it.each(["declarer", "rearhand"])("a chair left open takes the key from the bar of the %s", async (role) => {
        const { player } = await lived("a-chair-left-open", role, viewport, [{}]);
        await openMenu();
        await expect.element(menuRow(words["table.giveUp"])).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });
});

describe("at the width 1280", () => {
    it.each(EVERYONE)("the bar stays beside a standing request for the %s", async (role) => {
        const { player, people, transcript } = await viewing("a-request-with-the-running-points", role, DESKTOP);
        const body = Object.values(transcript.reads)[0]?.body;
        const { declarer, opponents } = (body as { hand: { playing: { running_points: Record<string, number> } } }).hand
            .playing.running_points;
        const sides: [string, string] =
            role === "watcher"
                ? [people.declarer ?? "", words["play.sideThem"]]
                : role === "declarer"
                  ? [words["result.sideYou"], words["result.sideThem"]]
                  : [people.declarer ?? "", words["play.sideUs"]];
        const bar = screen.getByRole("group", { name: words["result.trickPoints"], exact: true });
        await expect
            .element(
                plaque(wantsToGiveUp(people.declarer ?? "")).or(
                    plaque(waitingFor([people.rearhand ?? "", people.forehand ?? ""])),
                ),
            )
            .toBeVisible();
        await expect
            .element(
                bar.getByText(sentence(words["result.sidePoints"]({ side: sides[0], points: String(declarer) })), {
                    exact: true,
                }),
            )
            .toBeVisible();
        await expect
            .element(
                bar.getByText(sentence(words["result.sidePoints"]({ side: sides[1], points: String(opponents) })), {
                    exact: true,
                }),
            )
            .toBeVisible();
        expect(player.unexpected).toEqual([]);
    });
});
