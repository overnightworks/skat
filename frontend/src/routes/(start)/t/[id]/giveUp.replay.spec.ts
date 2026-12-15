import { afterEach, describe, expect, inject, it, vi } from "vitest";
import { page as screen } from "vitest/browser";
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

function transcriptOf(scenario: string, role: string): Transcript {
    const found = inject("transcripts").find((each) => each.scenario === scenario && each.role === role);
    if (found === undefined) throw new Error(`the backend recorded no ${scenario} for the ${role}`);
    return found;
}

let closeTable = (): void => {};
afterEach(() => {
    closeTable();
    vi.useRealTimers();
});

async function viewing(scenario: string, role: string, viewport: Viewport) {
    const transcript = transcriptOf(scenario, role);
    const table = await openTable(transcript, viewport);
    closeTable = table.close;
    return { ...table, people: transcript.people };
}

const key = (name: string) => screen.getByRole("button", { name, exact: true });
const crosses = () => screen.getByTitle(words["table.saidNo"], { exact: true });
const unanswered = () => screen.getByTitle(words["table.noAnswerYet"], { exact: true });
// The plaque's words sit beside an aria-hidden face, which an exact text search does not see through.
const plaque = (text: string) => screen.getByText(new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
const wantsToGiveUp = (name: string) => words["table.wantsToGiveUp"]({ name });
const waitingFor = (names: string[]) => words["table.waitingFor"]({ names: listFormat.format(names) });
const failureNote = () => screen.getByRole("status").filter({ hasText: words["table.commandFailed"] });

const menu = () =>
    screen.getByRole("main", { name: words["table.landmark"] }).getByRole("dialog", { name: words["table.menu"] });
const menuRow = (row: string) => menu().getByRole("button", { name: row, exact: true });

async function tapMenuRow(row: string): Promise<void> {
    if (menu().query() === null)
        await screen
            .getByRole("main", { name: words["table.landmark"] })
            .getByRole("button", { name: words["table.menu"] })
            .click();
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
        const { player } = await viewing("a-no", "forehand", viewport);
        await player.advance();

        await key(words["table.playOn"]).click();

        await expect.element(crosses()).toHaveLength(1);
        await expect.element(key(words["table.accept"])).toBeVisible();
        await expect.element(key(words["table.playOn"])).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a no puts a cross on its chair for the other opponent, who keeps both answers", async () => {
        const { player } = await viewing("a-no", "rearhand", viewport);

        await player.advance();

        await expect.element(crosses()).toHaveLength(1);
        await expect.element(key(words["table.playOn"])).toBeVisible();
        expect(player.unexpected).toEqual([]);
    });

    it("a no puts a cross on its chair for the declarer, who waits for the other opponent only", async () => {
        const { player, people } = await viewing("a-no", "declarer", viewport);

        await player.advance();

        await expect.element(crosses()).toHaveLength(1);
        await expect.element(plaque(waitingFor([people.rearhand ?? ""]))).toBeVisible();
        await expect.element(unanswered()).toHaveLength(1);
        expect(player.unexpected).toEqual([]);
    });

    it("the declarer's second tap with fewer cards asks the opponents with the request plaque", async () => {
        const { player, people } = await viewing("declarer-asks", "declarer", viewport);
        await player.advance();

        await tapMenuRow(words["table.giveUp"]);
        await tapMenuRow(words["table.giveUpSure"]);

        await expect.element(plaque(waitingFor([people.rearhand ?? "", people.forehand ?? ""]))).toBeVisible();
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

    it("an answer to a request a card took back shows the failure and ends nothing", async () => {
        const { player } = await viewing("a-card-took-the-request-back", "rearhand", viewport);
        await player.advance();

        await key(words["table.accept"]).click();

        await expect.element(failureNote()).toBeVisible();
        await expect.element(plaque(".")).not.toBeInTheDocument();
        expect(player.unexpected).toEqual([]);
    });

    it("a reload after the second no shows no notice and the game again", async () => {
        const { player, people } = await viewing("after-two-nos", "forehand", viewport);

        await expect.element(screen.getByRole("list", { name: words["play.handName"] })).toBeVisible();
        await expect.element(screen.getByTitle(words["table.saidNo"], { exact: true })).not.toBeInTheDocument();
        await expect.element(screen.getByText(words["table.playingOn"]({ names: "" }).trim())).not.toBeInTheDocument();
        expect(people.forehand).toBeDefined();
        expect(player.unexpected).toEqual([]);
    });
});
