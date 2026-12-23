import { EMOTES, spokenName, type Reaction } from "../../routes/(start)/reaction.ts";
import type { TurnOutcome } from "overnightworks-design";
import type { KitWords } from "overnightworks-design/words";
import type { Card, Position, Table, Word } from "../../routes/(start)/tables.ts";
import { words } from "../words.ts";
import { sitQuestionLine } from "#lib/openChair.ts";
import type { AnswerMark } from "#lib/giveUp.ts";
import { seriesRefusalNotice } from "#lib/series.ts";
import type { SeatRefusalLine } from "#lib/seatRefusal.ts";
import { auctionOf, declaringPlaqueOf, type AuctionScene, type ChairAuction, type DeclaringPlaque } from "./auction.ts";
import { chairScenes, type Nudging } from "./chairs.ts";
import { askedChair, type FreeChair } from "./choice.ts";
import { declareScene, NOTHING_DECLARED, type DeclareScene, type DeclareTalk } from "./declaring.ts";
import { followLine, handScene, type HandScene } from "./hand.ts";
import { lobbyKey, type LobbyKey } from "./lobbyKey.svelte.ts";
import { pageSentence, type PageState } from "./pageState.ts";
import { pushScene, type PushScene } from "./pushing.ts";
import type { LyingThrow, ReactionTalk } from "./reactionMoments.svelte.ts";
import { gameRows, requestScene, type GameRows, type RequestScene } from "./request.ts";
import { skatScene, type SkatScene } from "./skat.ts";
import { seriesEndScene, type NextSeriesChange, type SeriesEndScene } from "./seriesEnd.ts";
import {
    closedGamesScene,
    NOTHING_SERIES_TALK,
    seriesScene,
    type ClosedGames,
    type SeriesScene,
    type SeriesTalk,
} from "./seriesScene.ts";
import { NO_RESULT_INPUT, resultScene, type ResultInput, type ResultScene } from "./result.ts";
import { summaryScene, type SummaryScene } from "./summary.ts";
import {
    lastTrickScene,
    NO_TRICK_INPUT,
    trickScene,
    type LastTrickScene,
    type TrickInput,
    type TrickScene,
} from "./trick.ts";
import { tableRules, type RuleRow } from "../tableRules.ts";
import type { MotionSetId } from "../motionSets.ts";
import type { TurnStateAnswer } from "#lib/wire.ts";

// A look reads the table through this contract and never the routes or the wire, so the names it needs pass through here.
export type { Reaction } from "../../routes/(start)/reaction.ts";
export type { LyingThrow } from "./reactionMoments.svelte.ts";
/** An emote of the tray: one of the wire's reaction tokens. */
export type Emote = (typeof EMOTES)[number];
export type { Position, Sides } from "../../routes/(start)/tables.ts";
export { DEFAULT_TABLE_STYLE } from "#lib/wire.ts";
export { positionWord } from "../../routes/(start)/tables.ts";
export { roleWord } from "./chairs.ts";
export type { FreeChair } from "./choice.ts";
export type { LobbyKey } from "./lobbyKey.svelte.ts";
export type { AbortAnswer, Card } from "../../routes/(start)/tables.ts";
export type { AnswerMark, AskFace, AskView, GiveUpAnswer } from "#lib/giveUp.ts";
export type { GameRows, RequestScene } from "./request.ts";
export { ALL_POINTS } from "#lib/wire.ts";
export { BidChoice, HOLD_MILLISECONDS } from "./bidChoice.svelte.ts";
export { cardDrag, type CardActions } from "./cardDrag.svelte.ts";
export { ThinkingMark } from "./thinking.svelte.ts";
export type { HandCard, HandScene, KontraKeys } from "./hand.ts";
export type {
    ChoosingScene,
    DeclareHead,
    DeclareScene,
    DeclaringScene,
    DiscardingScene,
    GameKey,
    GameLevel,
    LevelKey,
} from "./declaring.ts";
export type { SideNames } from "#lib/playView.ts";
export type { PushScene } from "./pushing.ts";
export type { SkatScene } from "./skat.ts";
export type { RamschSummary, SummaryScene } from "./summary.ts";
export type { Chip, EyeCount, RamschView, ReckoningRow, ResultView } from "#lib/result.ts";
export type {
    AlwaysSwitch,
    DecidingCard,
    DecidingScene,
    ResultCard,
    ResultInput,
    ResultScene,
    WeiterKey,
} from "./result.ts";
export type { AuctionPlaque, AuctionScene, BidPart, ChairAuction, DeclaringPlaque, Standing } from "./auction.ts";
export type { Pile } from "#lib/playView.ts";
export type { FeltCard, LastTrickScene, TrickCard, TrickInPile, TrickInput, TrickScene } from "./trick.ts";
export type {
    GameSheetView,
    SheetCards,
    SheetCount,
    SheetEnd,
    SheetHand,
    SheetSeat,
    SheetTrick,
} from "#lib/gameSheet.ts";
export type { GameRow } from "#lib/series.ts";
export type { BlockPanel, BockChip, ClosedGames, GameCourse, SeriesScene, SheetPanel } from "./seriesScene.ts";
export type { EndCard, NextSeriesChange, NextSeriesPart, NextSheet, SeriesEndScene, StopKey } from "./seriesEnd.ts";
export type { StandingRow } from "#lib/series.ts";
export type { Skatblock, SkatblockColumn, SkatblockFoot, SkatblockRow, SkatblockTotal } from "./skatblock.ts";

/** What lies on the table for a look to draw: how often each object of the table was tapped at this table. */
export interface TableScene {
    readonly taps: Readonly<Partial<Record<Reaction, number>>>;
}

/**
 * A running turn as one answer states it: its runner's statement, with the whole seconds the thinking is shown for.
 * Every answer brings a statement of its own, so a count of the seconds starts with the answer that brought them.
 */
export type Thinking = TurnStateAnswer & { readonly thinking_seconds_left: number };

/**
 * Who sits on a chair: nobody, or a person or an agent under the name the table knows. An agent's `keepDays` are the
 * days its runner keeps what it remembers of its stay, none when its accept named none. `stopped` is why its turns do
 * not answer and `thinking` the turn its model works on, each as its runner stated it and none with nothing stated.
 */
export type Sitter =
    | { readonly kind: "free" }
    | { readonly kind: "person"; readonly name: string; readonly away: boolean }
    | {
          readonly kind: "agent";
          readonly name: string;
          readonly away: boolean;
          readonly keepDays: number | null;
          readonly stopped: TurnOutcome | null;
          readonly thinking: Thinking | null;
      };

/** What a chair holds of the running hand. */
export interface ChairHand {
    readonly position: Position;
    readonly dealer: boolean;
    readonly cardsLeft: number;
}

/** Where a chair stands as the viewer sees the table: the viewer's own is near, a watcher's third chair too. */
export type ChairPlace = "left" | "right" | "near";

/** The last Kontra or Re word a seat said in the running hand. */
export interface ChairWord {
    /** The word as the stamp shows it. */
    readonly text: string;
    /** The stamp's accessible name, which tells who said it. */
    readonly label: string;
    /** The word, for the look's colour. */
    readonly kind: Word;
}

/** Whether a chair plays the game or defends against it. */
export type ChairRole = "declarer" | "defender";

/** The coaster at a chair, which carries its sitter's running total. */
export interface ChairCoaster {
    /** The total as the coaster shows it, a negative one with its minus sign. */
    readonly text: string;
    /** The coaster's accessible name, which tells the total. */
    readonly name: string;
}

/** One chair of the table. A look draws it as a group that carries `name`, so every look tells a chair the same way. */
export interface ChairScene {
    readonly seat: number;
    readonly place: ChairPlace;
    readonly sitter: Sitter;
    /** The word a look draws for who sits there: the sitter's name, the viewer's own word or the free chair's. */
    readonly who: string;
    /** Whether `who` is a name somebody typed rather than skat's own word for the chair. */
    readonly whoTyped: boolean;
    /** The viewer's own chair. */
    readonly mine: boolean;
    /** None between hands. */
    readonly hand: ChairHand | null;
    readonly onTurn: boolean;
    /** The declarer's seat from the declaring on and through the result; none in a Ramsch, with a hand passed in and between hands. */
    readonly role: ChairRole | null;
    /** Whether the sitter has tapped „Weiter“ while the result stands; none for a free chair and while no result stands. */
    readonly ready: boolean | null;
    /** What the chair says of the auction. */
    readonly auction: ChairAuction;
    /** The chair pushed the skat on in the Ramsch's stage. */
    readonly pushed: boolean;
    /** The last Kontra or Re word the chair said in the running hand; none before one. */
    readonly word: ChairWord | null;
    /** The coaster with the sitter's running total; none for a free chair and, in a table's first series, before its first result. */
    readonly coaster: ChairCoaster | null;
    /** The name of the key that nudges the sitter, while this page offers it; none otherwise. */
    readonly bell: string | null;
    /** The line the sitter grumbles while the cowbell rings over the chair; none while it does not ring. */
    readonly grumble: string | null;
    /** The marks the chair carries beyond the auction: its answer to a question to the table, then the first card's cross. */
    readonly marks: readonly AnswerMark[];
    /** The cards the chair holds open to every viewer, in a hand's order; none while it holds none. */
    readonly open: readonly Card[] | null;
    /**
     * How many cards the chair holds face down beside it, one back each; none for the viewer's own chair, whose hand is
     * not the chair's to draw, for a chair whose cards lie open and between hands.
     */
    readonly faceDown: number | null;
    /** The chair's cards cannot be played while a request or the first card's wait holds them. */
    readonly held: boolean;
    /** What the viewer may do with the chair while nobody sits on it: a viewer who sits may invite to it; none for an occupied chair. */
    readonly free: FreeChair | null;
    /**
     * The chair's accessible name, which tells the chair's own facts. The parts that speak for themselves are left out:
     * `thinkingName` tells the thinking, the kit's part says the stopped outcome, and the word, the coaster, the bell,
     * the cowbell with its line, the held cards, the open hand and a free chair's keys each carry their own name.
     */
    readonly name: string;
    /**
     * The name while a look shows the mark of the sitter's thinking, which tells that too; none while no running turn
     * is stated.
     */
    readonly thinkingName: string | null;
}

/** The question a tap on a free chair asks while a hand runs: whose cards the sitter takes over, for the chair at `seat`. */
export interface SitQuestion {
    readonly seat: number;
    readonly line: string;
}

/** What the table says to this viewer besides the chairs: the notices that stand and the chair a tap asked about. */
export interface Said {
    /** The sentence about who has just taken or left a chair. */
    readonly notice: string | null;
    /** Who holds the chair the viewer tapped, once it was taken. */
    readonly taken: string | null;
    /** The kit's sentence for a chair the viewer was refused. */
    readonly refusal: SeatRefusalLine | null;
    /** What could not be sent, or another page's word about the last step. */
    readonly note: string;
    readonly asking: number | null;
    /** How many of the viewer's other tables wait for her. */
    readonly waiting: number;
    /** What the bid control says of a plan it took back, empty while nothing. */
    readonly planTakenBack: string;
}

/** What every state of the surface carries: the page's landmark, the key home and the sentence of a lost line. */
interface RoomScene {
    /** The landmark's name: the page's root is its main landmark and carries it. */
    readonly name: string;
    /** The key that takes the viewer to the lobby, with the count of her other tables that wait. */
    readonly lobby: LobbyKey;
    /** What the lost line says for as long as it is lost; none while it stands. */
    readonly status: string | null;
    /** The page lies in a call's frame, over the call's video, so the look draws no canvas of its own beyond its backdrops. */
    readonly framed: boolean;
}

/** One key of the tray: the emote it throws and the word that names it. */
export interface TrayKey {
    readonly emote: Emote;
    readonly word: string;
}

/** The reactions a look draws: the tray's keys, and the throws that lie on the felt as this page saw them arrive. */
export interface ReactionsScene {
    readonly tray: readonly TrayKey[];
    readonly thrown: readonly LyingThrow[];
    /** Who threw the latest of them and what, while it stays; none while nothing is thrown. */
    readonly sentence: string | null;
}

const TRAY: readonly TrayKey[] = EMOTES.map((emote) => ({ emote, word: spokenName(emote) }));
const NOTHING_THROWN: ReactionTalk = { thrown: [], sentence: null };

/** What the agents list follows and what the viewer may do with the agents, for the menu's row and a free chair's key. */
export interface AgentsScene {
    /** The table whose agents the list reads. */
    readonly tableId: string;
    /** The version of the latest table the page's stream brought; none before the first. */
    readonly streamedVersion: number | null;
    /** Which agents sit where, so a change of who sits changes it. */
    readonly seatedAgents: string;
    /** How many people watch without a chair. */
    readonly watchers: number;
    /** The server shows the agents control to the viewer, so the row and the chair's key stand. */
    readonly shown: boolean;
    /** The stopped outcome each seated agent states, by the agent's name; an agent that states none is absent. */
    readonly stopped: Readonly<Record<string, TurnOutcome>>;
}

/** The stopped outcome each agent on a chair states, by the agent's name, so a row of the list follows the chair. */
function stoppedOutcomes(chairs: readonly ChairScene[]): Readonly<Record<string, TurnOutcome>> {
    return Object.fromEntries(
        chairs.flatMap(({ sitter }) =>
            sitter.kind === "agent" && sitter.stopped !== null ? [[sitter.name, sitter.stopped]] : [],
        ),
    );
}

/** The whole table for a look that draws the whole surface. */
export interface TableSurfaceScene extends TableScene, RoomScene {
    /** None: the page shows a running table. */
    readonly page: null;
    /** The three chairs, the viewer's own last. */
    readonly chairs: readonly ChairScene[];
    /** The seats whose chair shows the call's video through, as the call placed them; the look draws such a chair bare in the box it marks as the chair. */
    readonly seeThrough: ReadonlySet<number>;
    /** How many people watch without a chair. */
    readonly watchers: number;
    /** The viewer sits at the table, so the menu offers to stand. */
    readonly seated: boolean;
    /** A hand runs, so standing asks a second tap. */
    readonly handRuns: boolean;
    /** The open question before a sit, while its chair is still open. */
    readonly question: SitQuestion | null;
    /** The sentence about who has just taken or left a chair, while it stands. */
    readonly notice: string | null;
    /** The sentence that names who got the chair the viewer tapped, while it stands. */
    readonly taken: string | null;
    /** The kit's sentence for a refused chair, while it stands. */
    readonly refusal: SeatRefusalLine | null;
    /** The sentence that says a command could not be sent, while it stands. */
    readonly note: string | null;
    /** The viewer's own hand; none for a watcher and between hands. */
    readonly hand: HandScene | null;
    /** The skat face down on the felt; none between hands and once it is taken. */
    readonly skat: SkatScene | null;
    /**
     * The dealer's deck, which lies on the felt while the page deals the hand: the chair at whose side it lies, the
     * dealer's. None while nothing is dealt, which is every table a page finds dealt.
     */
    readonly deck: ChairPlace | null;
    /** The viewer plays a card that is on its way, so no other card takes a tap. */
    readonly cardUnderWay: boolean;
    /** What the card led asks the viewer to follow, on the viewer's turn. */
    readonly follow: string | null;
    /** The running game or Ramsch as every viewer reads it. */
    readonly summary: SummaryScene | null;
    /** The trick on the felt and each chair's pile; none while no game or Ramsch is played. */
    readonly trick: TrickScene | null;
    /** The key that shows the last trick again; every running table carries it, so it stands through the auction and between hands. */
    readonly lastTrick: LastTrickScene;
    /** The card of the game's end with the „Weiter“ key; none while the standings stand or a proposal to end the series asks the table, and after its refusal the card returns. */
    readonly result: ResultScene | null;
    /** The motion set in force; none while the app or the device asks for no motion, so no movement of a look runs. */
    readonly motion: MotionSetId | undefined;
    /** The rules the table plays by, one row each; a table on the official rules has the one row of them, and a table whose rules are not known none. */
    readonly rules: readonly RuleRow[];
    /** The auction: what stands on the felt and the viewer's bid control. */
    readonly auction: AuctionScene;
    /** Who decides at which bid, while the declarer decides; none once the game is declared, in a Ramsch and between hands. */
    readonly declaringPlaque: DeclaringPlaque | null;
    /** The sentence that says a plan was taken back, while it stands. */
    readonly planTakenBack: string | null;
    /** The request that asks the table, which answers through it; none while no request stands. */
    readonly request: RequestScene | null;
    /** The rows of the menu's game group. */
    readonly game: GameRows;
    /** The agents the viewer may call or send away. */
    readonly agents: AgentsScene;
    /** The declarer's tray: the choice, the two cards put back and the game with its levels; none for everyone else and once the game is declared. */
    readonly declaring: DeclareScene | null;
    /** The series' count, its Bock chip and the list of its games while it is open; none before the first deal and once the series is over. */
    readonly series: SeriesScene | null;
    /** The series' end: the standings with the next series and the keys that go on; none while no standings stand. */
    readonly seriesEnd: SeriesEndScene | null;
    /** The tray of the seat on turn before a Ramsch: take or push the skat, then the two cards put back; none for everyone else and once the stage is over. */
    readonly pushing: PushScene | null;
    /** The tray of emotes and what is thrown onto the felt. */
    readonly reactions: ReactionsScene;
}

/** The surface while the page shows no running table: the empty room, which holds no fact of any table. */
export interface PageScene extends RoomScene {
    readonly page: PageState;
    /** The games of an ended table that finished some: its block, and the game opened from it; none for every other state. */
    readonly games: ClosedGames | null;
}

/** What a look that draws the whole surface draws: a running table, or the page's state without one. */
export type SurfaceScene = TableSurfaceScene | PageScene;

function questionOf(table: Table, asking: number | null): SitQuestion | null {
    const chair = askedChair(table, asking);
    return chair === undefined ? null : { seat: chair.seat, line: sitQuestionLine(chair.former_holder_name) };
}

/** What the viewer has done with her hand: the card a first tap lifted on turn, the card chosen ahead, and the version a card was sent at. */
export interface Played {
    readonly lifted: Card | null;
    readonly ahead: Card | null;
    readonly sentAtVersion: number | null;
}

const NOTHING_PLAYED: Played = { lifted: null, ahead: null, sentAtVersion: null };

/** What the page holds of the agents' control: the stream's newest version and which agents sit, and whether the server shows the control. */
export interface AgentsTalk {
    readonly streamedVersion: number | null;
    readonly seatedAgents: string;
    readonly shown: boolean;
}

const NOTHING_AGENTS: AgentsTalk = { streamedVersion: null, seatedAgents: "", shown: false };

/** What the page holds besides the table and what was said: the viewer's hand, the result, the trick, the connection and the auction. */
export interface Happenings {
    readonly played?: Played;
    readonly result?: ResultInput;
    readonly trick?: TrickInput;
    readonly status?: string | null;
    readonly auctionWon?: boolean;
    /** What the reactions' moment tells: the throws this page saw arrive, and the latest one's sentence. */
    readonly reactions?: ReactionTalk;
    /** The page deals the hand it saw dealt: the deck lies on the felt, and the viewer's bid keys wait for the last card. */
    readonly dealing?: boolean;
    readonly declaring?: DeclareTalk;
    readonly series?: SeriesTalk;
    /** The next series' sheet the viewer opened. */
    readonly nextSeries?: NextSeriesChange | null;
    readonly agents?: AgentsTalk;
    /** What the page holds of the nudge: the chairs it offers the bell at, and the line each grumbles while its cowbell rings. */
    readonly nudging?: Nudging;
    /** What the page holds of the call it lies framed in; none outside a call. */
    readonly call?: CallTalk;
}

/** What the page holds of the call it lies framed in: that it does, and the seats whose chair shows the call's video through. */
export interface CallTalk {
    readonly framed: boolean;
    readonly seeThrough: ReadonlySet<number>;
}

const NO_CALL: CallTalk = { framed: false, seeThrough: new Set() };

/** The sentences about the chairs the surface shows: what could not be sent or the refused proposal's notice, who got a taken chair, the note, and a plan taken back. */
function sentencesAboutChairs(
    table: Table,
    said: Said,
): Pick<TableSurfaceScene, "notice" | "taken" | "refusal" | "note" | "planTakenBack"> {
    return {
        notice: said.notice ?? seriesRefusalNotice(table)?.text ?? null,
        taken: said.taken === null ? null : `${words["table.seatTaken"]} ${said.taken}`,
        refusal: said.refusal,
        note: said.note === "" ? null : said.note,
        planTakenBack: said.planTakenBack === "" ? null : said.planTakenBack,
    };
}

// The dealer's side of the felt, where the deck lies while the page deals; none while it deals nothing or nobody gives.
function deckSide(chairs: readonly ChairScene[], dealing: boolean): ChairPlace | null {
    const dealer = dealing ? chairs.find((chair) => chair.hand?.dealer) : undefined;
    return dealer?.place ?? null;
}

/** The scene of a running table as the page shows it. */
export function surfaceScene(
    table: Table,
    kitWords: KitWords,
    taps: TableScene["taps"],
    said: Said,
    {
        played = NOTHING_PLAYED,
        result = NO_RESULT_INPUT,
        trick = NO_TRICK_INPUT,
        status = null,
        auctionWon = false,
        dealing = false,
        declaring = NOTHING_DECLARED,
        series = NOTHING_SERIES_TALK,
        nextSeries = null,
        reactions = NOTHING_THROWN,
        agents = NOTHING_AGENTS,
        nudging,
        call = NO_CALL,
    }: Happenings = {},
): TableSurfaceScene {
    const chairs = chairScenes(table, kitWords, { trickMoving: trick.stage.phase !== "settled", auctionWon, nudging });
    return {
        page: null,
        status,
        framed: call.framed,
        name: words["table.landmark"],
        chairs,
        seeThrough: call.seeThrough,
        taps,
        watchers: table.watchers,
        seated: table.chairs.some((chair) => chair.is_mine),
        handRuns: table.hand !== null,
        question: questionOf(table, said.asking),
        ...sentencesAboutChairs(table, said),
        hand: handScene(table, played.lifted, result.sentFrom, declaring, played.ahead),
        skat: skatScene(table),
        deck: deckSide(chairs, dealing),
        cardUnderWay: played.sentAtVersion === table.version,
        follow: followLine(table),
        summary: summaryScene(table),
        trick: trickScene(table, trick),
        lastTrick: lastTrickScene(table, trick),
        result: resultScene(table, result),
        motion: trick.motion,
        lobby: lobbyKey(said.waiting),
        rules: table.options === null ? [] : tableRules(table.options, table.bock).rows,
        auction: auctionOf(table, dealing),
        declaringPlaque: declaringPlaqueOf(table, auctionWon),
        request: requestScene(table, result.sentFrom),
        game: gameRows(table, result.sentFrom),
        agents: { ...agents, tableId: table.id, watchers: table.watchers, stopped: stoppedOutcomes(chairs) },
        declaring: declareScene(table, declaring, result.sentFrom === table.version),
        series: seriesScene(table, series),
        seriesEnd: seriesEndScene(table, result.sentFrom, nextSeries),
        pushing: pushScene(table, declaring.picked.length, result.sentFrom === table.version),
        reactions: { tray: TRAY, thrown: reactions.thrown, sentence: reactions.sentence },
    };
}

/** The scene of a page that shows no running table. */
export function pageScene(
    page: PageState,
    status: string | null,
    waiting: number,
    series: SeriesTalk = NOTHING_SERIES_TALK,
    framed = false,
): PageScene {
    return {
        name: words["table.landmark"],
        page,
        status,
        framed,
        lobby: lobbyKey(waiting),
        games: page.kind === "closed" ? closedGamesScene(series) : null,
    };
}

/** The one sentence about the chairs a look draws for the eye: who got a taken chair, else what could not be sent, else why a chair was refused, else a plan taken back, else who left or sat. */
export function seatSentence(scene: TableSurfaceScene): string | null {
    return scene.taken ?? scene.note ?? scene.refusal?.text ?? scene.planTakenBack ?? scene.notice;
}

/** What the surface says aloud: a page state's sentence with the failure of its games' read, or the table's: the result's sentence while it stands, the series' end, then the sentence about the chairs, then the series' list's failure, and last who threw what. */
export function told(scene: SurfaceScene): string | null {
    const sentences = (
        scene.page === null
            ? [
                  scene.result?.said === true ? scene.result.sentence : null,
                  scene.seriesEnd?.sentence ?? null,
                  seatSentence(scene),
                  scene.series?.said ?? null,
                  scene.reactions.sentence,
              ]
            : [pageSentence(scene.page), scene.games?.said ?? null]
    ).filter((sentence) => sentence !== null);
    return sentences.length === 0 ? null : sentences.join(". ");
}

/**
 * Which move an object makes after this many taps: the two moves alternate, so a CSS animation that names one of them
 * starts anew at every tap without the button being made again. None before the first tap.
 */
export function beatAfter(taps: number): "odd" | "even" | undefined {
    if (taps === 0) return undefined;
    return taps % 2 === 1 ? "odd" : "even";
}

/** What an object of the table is called, as its accessible name and as the table announces it. */
export function objectName(object: Reaction): string {
    return spokenName(object);
}
