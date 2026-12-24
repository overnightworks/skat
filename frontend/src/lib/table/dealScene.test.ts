import { loadKitWords } from "overnightworks-design/words";
import { describe, expect, it } from "vitest";
import { REARHAND, table } from "#lib/cues.fixtures.ts";
import { seriesAt } from "#lib/series.fixtures.ts";
import { seriesGameText } from "#lib/series.ts";
import { language, words } from "#lib/words.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { chairScenes } from "./chairs.ts";
import { dealScene, type Dealing, type DealScene } from "./dealScene.ts";

const kitWords = await loadKitWords(language);

// A hand the chair of Hinterhand gives, in a series; `changes` are what a case is about.
function dealt(changes: Partial<Table> = {}): Table {
    return { ...table(1, [10, 10, 10], { declaring: null }), series: seriesAt(), ...changes };
}

const BETWEEN_HANDS: Table = dealt({ hand: null, chairs: dealt().chairs.map((chair) => ({ ...chair, hand: null })) });

// The deal as the stage counts it once its first packet has left the deck.
const STARTED: Dealing = { step: 0 };
const dealAt = (shown: Table, dealing: Dealing | null): DealScene | null =>
    dealScene(shown, chairScenes(shown, kitWords), dealing);
const statesAt = (step: number | null): string[] =>
    (dealAt(dealt(), { step }) as DealScene).steps.map(({ state }) => state);
const dealerOf = (shown: Table) => shown.chairs.find((chair) => chair.seat === REARHAND);

describe("the deal a page plays", () => {
    it("lies at the dealer's side", () => {
        const shown = dealt();
        const dealerPlace = chairScenes(shown, kitWords).find((chair) => chair.hand?.dealer)?.place;

        expect(dealerPlace).toBeDefined();
        expect(dealAt(shown, STARTED)?.side).toBe(dealerPlace);
    });

    it("names its steps as the dealer deals them: three, the skat with its count, four and three", () => {
        const labels = (dealAt(dealt(), STARTED) as DealScene).steps.map(({ label }) => label);

        expect(labels).toEqual(["3", `${words["table.sheetSkat"]} 2`, "4", "3"]);
    });

    it.each([
        { step: 0, states: ["lit", "quiet", "quiet", "quiet"] },
        { step: 1, states: ["done", "lit", "quiet", "quiet"] },
        { step: 2, states: ["done", "done", "lit", "quiet"] },
        { step: 3, states: ["done", "done", "done", "lit"] },
        { step: 4, states: ["done", "done", "done", "done"] },
    ])("lights the step being dealt and draws those before it done at step $step", ({ step, states }) => {
        expect(statesAt(step)).toEqual(states);
    });

    it("lights no step while no packet has left the deck", () => {
        expect(statesAt(null)).toEqual(["quiet", "quiet", "quiet", "quiet"]);
    });

    it("says in its badge who gives, parted at the dealer's name, and which game of the series it is", () => {
        const shown = dealt();
        const name = dealerOf(shown)?.occupant_name as string;

        const { gives, game } = (dealAt(shown, STARTED) as DealScene).badge;

        expect(gives?.name).toBe(name);
        expect([gives?.before, gives?.name, gives?.after].join("")).toBe(words["table.gives"]({ name }));
        expect(game).toBe(seriesGameText(shown));
        expect(seriesGameText(shown)).not.toBeNull();
    });

    it("names no game on a table without a series", () => {
        expect(dealAt(dealt({ series: null }), STARTED)?.badge.game).toBeNull();
    });

    it("names nobody who gives while the dealer's chair is empty", () => {
        const shown = dealt();
        const emptied = {
            ...shown,
            chairs: shown.chairs.map((chair) => (chair.seat === REARHAND ? { ...chair, occupant_name: null } : chair)),
        };

        expect(dealAt(emptied, STARTED)?.badge.gives).toBeNull();
    });

    it.each([
        { name: "the page deals nothing", shown: dealt(), dealing: null },
        { name: "no chair gives", shown: BETWEEN_HANDS, dealing: STARTED },
    ])("is none while $name", ({ shown, dealing }) => {
        expect(dealAt(shown, dealing)).toBeNull();
    });
});
