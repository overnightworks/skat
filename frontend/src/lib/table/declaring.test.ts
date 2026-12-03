import { describe, expect, it } from "vitest";
import { declaringAt, MIDDLEHAND, table } from "#lib/cues.fixtures.ts";
import { words } from "#lib/words.ts";
import type { Declaring, Game, Hand, Stage, Table } from "../../routes/(start)/tables.ts";
import {
    afterTap,
    declarationOf,
    declareScene,
    levelsOf,
    NOTHING_DECLARED,
    type DeclareScene,
    type DeclareTalk,
    type GameLevel,
} from "./declaring.ts";

const SUITS: Game[] = ["karo", "herz", "pik", "kreuz"];

// The auction ended and the viewer, who sits at the middlehand's chair, decides at `stage`; `watcher` sits nowhere.
function decidingAt(stage: Declaring["stage"], viewer: { seat: number | null } = { seat: MIDDLEHAND }): Table {
    const dealt = table(1, [10, 10, 10], { declaring: declaringAt(stage) });
    return {
        ...dealt,
        chairs: dealt.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === viewer.seat })),
        hand: { ...(dealt.hand as Hand), own_cards: [] },
    };
}

function sceneAt(stage: Stage, talk: Partial<DeclareTalk> = {}, busy = false): DeclareScene | null {
    return declareScene(decidingAt(stage), { ...NOTHING_DECLARED, ...talk }, busy);
}

describe("levelsOf", () => {
    it.each(SUITS.concat("grand"))("offers %s under Hand Hand, Schneider, Schwarz and Ouvert", (game) => {
        expect(levelsOf(game, true)).toEqual(["hand", "schneider", "schwarz", "ouvert"]);
    });

    it.each(SUITS.concat("grand"))("offers %s after the take no level", (game) => {
        expect(levelsOf(game, false)).toEqual([]);
    });

    it("offers Null under Hand Hand and Ouvert, and after the take Ouvert alone", () => {
        expect(levelsOf("null", true)).toEqual(["hand", "ouvert"]);
        expect(levelsOf("null", false)).toEqual(["ouvert"]);
    });
});

describe("afterTap", () => {
    it.each<[string, GameLevel[], GameLevel, GameLevel[]]>([
        ["a tap on Schneider ticks it", [], "schneider", ["schneider"]],
        ["a tap on Schwarz ticks Schneider too", [], "schwarz", ["schneider", "schwarz"]],
        ["a tap on Ouvert ticks every level below it", [], "ouvert", ["schneider", "schwarz", "ouvert"]],
        [
            "a tap on the highest ticked level clears it alone",
            ["schneider", "schwarz", "ouvert"],
            "ouvert",
            ["schneider", "schwarz"],
        ],
        [
            "a tap on a lower ticked level clears the levels above it",
            ["schneider", "schwarz", "ouvert"],
            "schneider",
            ["schneider"],
        ],
        ["a tap on the only ticked level clears it", ["schneider"], "schneider", []],
        [
            "a tap on a level above the ticked ones ticks up to it",
            ["schneider"],
            "ouvert",
            ["schneider", "schwarz", "ouvert"],
        ],
    ])("%s", (_case, ticked, level, expected) => {
        expect(afterTap("herz", ticked, level)).toEqual(expected);
    });

    it("toggles Ouvert alone in Null", () => {
        expect(afterTap("null", [], "ouvert")).toEqual(["ouvert"]);
        expect(afterTap("null", ["ouvert"], "ouvert")).toEqual([]);
    });

    it("never changes the level Hand", () => {
        expect(afterTap("herz", ["schneider"], "hand")).toEqual(["schneider"]);
        expect(afterTap("null", [], "hand")).toEqual([]);
    });
});

describe("declarationOf", () => {
    it("declares nothing before a game is chosen", () => {
        expect(declarationOf({ hand: true, game: null, ticked: [] })).toBeNull();
    });

    it.each<[string, boolean, Game, GameLevel[], object]>([
        ["a suit after the take", false, "herz", [], { hand: false, ouvert: false, announcement: "none" }],
        ["Hand from the Hand step", true, "grand", [], { hand: true, ouvert: false, announcement: "none" }],
        [
            "Schneider as the announcement",
            true,
            "pik",
            ["schneider"],
            { hand: true, ouvert: false, announcement: "schneider" },
        ],
        [
            "the highest announcement",
            true,
            "pik",
            ["schneider", "schwarz"],
            { hand: true, ouvert: false, announcement: "schwarz" },
        ],
        [
            "Ouvert, which carries Schwarz",
            true,
            "grand",
            ["schneider", "schwarz", "ouvert"],
            { hand: true, ouvert: true, announcement: "schwarz" },
        ],
        ["Null Hand", true, "null", [], { hand: true, ouvert: false, announcement: "none" }],
        ["Null ouvert after the take", false, "null", ["ouvert"], { hand: false, ouvert: true, announcement: "none" }],
        ["Null ouvert Hand", true, "null", ["ouvert"], { hand: true, ouvert: true, announcement: "none" }],
    ])("gives the step for %s", (_case, hand, game, ticked, fields) => {
        expect(declarationOf({ hand, game, ticked })).toEqual({ action: "declare", game, ...fields });
    });
});

describe("declareScene", () => {
    it("heads the choice with who plays and who plays against the declarer", () => {
        const scene = sceneAt("choosing");
        expect(scene).toMatchObject({
            stage: "choosing",
            head: {
                youPlay: words["declare.youPlay"],
                againstYou: words["declare.againstYou"]({ first: "player 1", second: "player 3" }),
            },
        });
    });

    it("moves from the choice to the games once Hand is chosen", () => {
        expect(sceneAt("choosing", { hand: true })).toMatchObject({ stage: "declaring" });
    });

    it("counts the picked cards and allows the put-back at two", () => {
        const one = { picked: [{ suit: "herz", rank: "ace" }] } as const;
        const two = { picked: [...one.picked, { suit: "pik", rank: "ten" }] } as const;
        expect(sceneAt("discarding")).toMatchObject({ stage: "discarding", picked: 0, mayPutBack: false });
        expect(sceneAt("discarding", one)).toMatchObject({ picked: 1, mayPutBack: false });
        expect(sceneAt("discarding", two)).toMatchObject({ picked: 2, mayPutBack: true });
        expect(sceneAt("discarding", two, true)).toMatchObject({ mayPutBack: false, busy: true });
    });

    it("stands the six games in one row, none pressed before a game is chosen", () => {
        const scene = sceneAt("picked") as Extract<DeclareScene, { stage: "declaring" }>;
        expect(scene.games.map((key) => key.game)).toEqual(["karo", "herz", "pik", "kreuz", "grand", "null"]);
        expect(scene.games.some((key) => key.pressed)).toBe(false);
        expect(scene).toMatchObject({
            levels: [],
            noLevels: null,
            tapAGame: words["declare.tapAGame"],
            mayDeclare: false,
        });
    });

    it("shows the chosen game's levels, Hand ticked and fixed, and lets it be declared", () => {
        const scene = sceneAt("choosing", { hand: true, game: "herz", ticked: ["schneider"] });
        expect(scene).toMatchObject({
            tapAGame: null,
            mayDeclare: true,
            levels: [
                { level: "hand", ticked: true, fixed: true },
                { level: "schneider", ticked: true, fixed: false },
                { level: "schwarz", ticked: false, fixed: false },
                { level: "ouvert", ticked: false, fixed: false },
            ],
        });
        expect((scene as Extract<DeclareScene, { stage: "declaring" }>).games.filter((key) => key.pressed)).toEqual([
            expect.objectContaining({ game: "herz" }),
        ]);
    });

    it("says after the take that a suit has no level, and offers Null Ouvert alone", () => {
        expect(sceneAt("picked", { game: "pik" })).toMatchObject({
            levels: [],
            noLevels: words["declare.noLevelAfterTake"],
        });
        expect(sceneAt("picked", { game: "null" })).toMatchObject({
            levels: [{ level: "ouvert", ticked: false, fixed: false }],
            noLevels: null,
        });
    });

    it("keeps the games from being declared while a step is under way", () => {
        expect(sceneAt("picked", { game: "pik" }, true)).toMatchObject({ mayDeclare: false, busy: true });
    });

    it.each<[string, Table]>([
        ["a watcher", decidingAt("choosing", { seat: null })],
        ["a defender", decidingAt("choosing", { seat: 1 })],
        ["the declarer once the game is declared", decidingAt("declared")],
    ])("draws no tray for %s", (_who, onlooker) => {
        expect(declareScene(onlooker, NOTHING_DECLARED, false)).toBeNull();
    });
});
