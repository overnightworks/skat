import { GAME_TOKENS } from "#lib/wire.ts";
import { words } from "#lib/words.ts";
import {
    declarerStage,
    gameWord,
    SKAT_SIZE,
    type Announcement,
    type Card,
    type DeclaringStep,
    type Game,
    type Table,
} from "../../routes/(start)/tables.ts";
import { nameIn } from "./auction.ts";

/** A level of a game the declarer ticks: Hand, which the Hand step gives, and the three she may tap. */
export type GameLevel = "hand" | "schneider" | "schwarz" | "ouvert";

/** The levels a tap ticks, lowest first: Ouvert carries Schwarz, which carries Schneider. */
const TAPPED_LEVELS = ["schneider", "schwarz", "ouvert"] as const satisfies readonly GameLevel[];

/** What the declarer has chosen: the Hand step, the game and the levels she ticked above Hand. */
export interface DeclareChoice {
    readonly hand: boolean;
    readonly game: Game | null;
    readonly ticked: readonly GameLevel[];
}

/** What the declarer has done on her page, which a reload forgets: her choice and the cards she picked for the skat. */
export interface DeclareTalk extends DeclareChoice {
    readonly picked: readonly Card[];
}

/** Nothing chosen and nothing picked, as on a table the page has just opened or left. */
export const NOTHING_DECLARED: DeclareTalk = { hand: false, game: null, ticked: [], picked: [] };

/** The levels the game offers: Hand's when the Hand step was taken, none after the take for a suit or Grand. */
export function levelsOf(game: Game, hand: boolean): readonly GameLevel[] {
    if (game === "null") return hand ? ["hand", "ouvert"] : ["ouvert"];
    return hand ? ["hand", ...TAPPED_LEVELS] : [];
}

/**
 * The levels ticked after a tap on `level`. A tap ticks the level and every level below it; a tap on the highest
 * ticked level clears that level alone, and a tap on a lower ticked one clears the levels above it. In Null, Ouvert
 * toggles alone, and Hand never changes.
 */
export function afterTap(game: Game, ticked: readonly GameLevel[], level: GameLevel): readonly GameLevel[] {
    if (level === "hand") return ticked;
    if (game === "null") return ticked.includes("ouvert") ? [] : ["ouvert"];
    const place = TAPPED_LEVELS.indexOf(level);
    const clears = ticked.includes(level) && !ticked.includes(TAPPED_LEVELS[place + 1] as GameLevel);
    return TAPPED_LEVELS.slice(0, clears ? place : place + 1);
}

function announcementOf(ticked: readonly GameLevel[]): Announcement {
    if (ticked.includes("schwarz")) return "schwarz";
    return ticked.includes("schneider") ? "schneider" : "none";
}

/** The declare step a choice makes; none before a game is chosen. */
export function declarationOf({
    hand,
    game,
    ticked,
}: DeclareChoice): Extract<DeclaringStep, { action: "declare" }> | null {
    if (game === null) return null;
    return { action: "declare", game, hand, ouvert: ticked.includes("ouvert"), announcement: announcementOf(ticked) };
}

/** One of the six game keys of the row. */
export interface GameKey {
    readonly game: Game;
    readonly name: string;
    readonly pressed: boolean;
}

/** One level of the chosen game; Hand stands ticked and fixed after the Hand step. */
export interface LevelKey {
    readonly level: GameLevel;
    readonly name: string;
    readonly ticked: boolean;
    readonly fixed: boolean;
}

/** The two sentences that head the choice: who plays, and who plays against the declarer. */
export interface DeclareHead {
    readonly youPlay: string;
    readonly againstYou: string;
}

/** The declarer's choice between the skat and Hand, with the busy flag of the step under way. */
export interface ChoosingScene {
    readonly stage: "choosing";
    readonly head: DeclareHead;
    readonly busy: boolean;
}

/** The two cards the declarer picks from the twelve. */
export interface DiscardingScene {
    readonly stage: "discarding";
    readonly picked: number;
    /** The put-back may be sent: two are picked and no step is under way. */
    readonly mayPutBack: boolean;
    readonly busy: boolean;
}

/** The row of games with the levels of the chosen one. */
export interface DeclaringScene {
    readonly stage: "declaring";
    readonly games: readonly GameKey[];
    /** The chosen game's levels; none before a game is chosen and for a suit or Grand after the take. */
    readonly levels: readonly LevelKey[];
    /** What stands in place of levels that a suit or Grand has none of after the take; none otherwise. */
    readonly noLevels: string | null;
    /** What stands beside the declare key until a game is tapped; none once one is. */
    readonly tapAGame: string | null;
    /** A game is chosen and no step is under way. */
    readonly mayDeclare: boolean;
    readonly busy: boolean;
}

/** What the declarer's tray draws at its stage. */
export type DeclareScene = ChoosingScene | DiscardingScene | DeclaringScene;

function headOf(table: Table): DeclareHead {
    const [first, second] = table.chairs.filter((chair) => !chair.is_mine).map(nameIn) as [string, string];
    return {
        youPlay: words["declare.youPlay"],
        againstYou: words["declare.againstYou"]({ first, second }),
    };
}

function levelKey(level: GameLevel, ticked: readonly GameLevel[]): LevelKey {
    const names: Record<GameLevel, string> = {
        hand: words["declare.hand"],
        schneider: words["declare.levelSchneider"],
        schwarz: words["declare.levelSchwarz"],
        ouvert: words["declare.levelOuvert"],
    };
    return { level, name: names[level], ticked: level === "hand" || ticked.includes(level), fixed: level === "hand" };
}

function declaringScene({ hand, game, ticked }: DeclareChoice, busy: boolean): DeclaringScene {
    const offered = game === null ? [] : levelsOf(game, hand);
    return {
        stage: "declaring",
        games: GAME_TOKENS.map((each) => ({ game: each, name: gameWord(each), pressed: each === game })),
        levels: offered.map((level) => levelKey(level, ticked)),
        noLevels: game !== null && offered.length === 0 ? words["declare.noLevelAfterTake"] : null,
        tapAGame: game === null ? words["declare.tapAGame"] : null,
        mayDeclare: game !== null && !busy,
        busy,
    };
}

/** The declarer's tray, or none for everyone else and once the game is declared; `busy` is a step under way. */
export function declareScene(table: Table, talk: DeclareTalk, busy: boolean): DeclareScene | null {
    const stage = declarerStage(table);
    if (stage === null) return null;
    if (stage === "discarding") {
        return { stage, picked: talk.picked.length, mayPutBack: !busy && talk.picked.length === SKAT_SIZE, busy };
    }
    if (stage === "choosing" && !talk.hand) return { stage, head: headOf(table), busy };
    return declaringScene({ ...talk, hand: stage === "choosing" }, busy);
}
