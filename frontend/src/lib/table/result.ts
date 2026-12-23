import { outcomeSeal, type DecidingTrick, type Seal } from "#lib/closingHand.ts";
import {
    declaredResult,
    type Chip,
    ramschResultView,
    resultView,
    weiterBar,
    type RamschView,
    type ResultView,
} from "#lib/result.ts";
import { seriesEndProposed, seriesOver, standingsView } from "#lib/series.ts";
import { words } from "#lib/words.ts";
import { cardName, type Card, type Table } from "../../routes/(start)/tables.ts";
import { gameCourse, type GameCourse, type SeriesTalk } from "./seriesScene.ts";

/** What a page knows of the result besides the table: what it saw appear, and the step it sent. */
export interface ResultInput {
    /** The ordinal of the result that appeared while the page watched. */
    readonly counted: number | null;
    /** The trick that decided a game before its tenth, shown as the stage stood still. */
    readonly still: DecidingTrick | null;
    /** The ordinal whose sentence the table is still saying. */
    readonly said: number | null;
    /** The version a step was sent from, while it is under way. */
    readonly sentFrom: number | null;
    /** The read of the game's sheet, which the result draws as the course. */
    readonly course: SeriesTalk["sheet"];
}

export const NO_RESULT_INPUT: ResultInput = {
    counted: null,
    still: null,
    said: null,
    sentFrom: null,
    course: { view: null, failed: false },
};

/** The card a game's end draws: a declared game's, or a Ramsch's. */
export type ResultCard =
    { readonly kind: "declared"; readonly view: ResultView } | { readonly kind: "ramsch"; readonly view: RamschView };

/** One card of the trick that decided the game early, with who laid it and whether it took the trick. */
export interface DecidingCard {
    readonly seat: number;
    readonly card: Card;
    readonly name: string;
    /** The initial of whoever laid it, and whether it is of a name a person typed. */
    readonly player: string;
    readonly typed: boolean;
    readonly took: boolean;
    /** How the declarer's game ended, on the card that took the trick. */
    readonly seal: Seal | null;
}

export interface DecidingScene {
    readonly name: string;
    readonly cards: readonly DecidingCard[];
}

/** The game's course under the reckoning, as the list's sheet draws it, with the heading that names it. */
export interface CourseScene {
    readonly name: string;
    readonly course: GameCourse;
}

/** The key under the card: a tap, or who the table waits for. `pressable` is false while the tap is under way. */
export type WeiterKey =
    | { readonly kind: "tap"; readonly word: string; readonly pressable: boolean }
    | { readonly kind: "wait"; readonly text: string };

/** The „immer weiter“ switch beside the key: `on` is the word the person's chair holds. */
export interface AlwaysSwitch {
    readonly name: string;
    readonly on: boolean;
}

/** The card of a game's end as every viewer reads it, with the key that goes on; none for a watcher's key. */
export interface ResultScene {
    /** The card's region name. */
    readonly name: string;
    readonly card: ResultCard;
    /** The tags of the game: a declared game's are held or ticked, a Ramsch's are all ticked. */
    readonly chips: readonly Chip[];
    readonly deciding: DecidingScene | null;
    /** The game's course; none while the table plays no series, which lists no game. */
    readonly course: CourseScene | null;
    /** The result appeared while this page watched, so only this page counts and moves it. */
    readonly appeared: boolean;
    /** What the table says when the result appears: the heading, the game and the score. */
    readonly sentence: string;
    /** The table is saying `sentence` now. */
    readonly said: boolean;
    readonly weiter: WeiterKey | null;
    /** The switch that says „Weiter“ after every result; none for a watcher and after the series' last game. */
    readonly always: AlwaysSwitch | null;
}

function decidingOf({ trick, declarerWon }: DecidingTrick): DecidingScene {
    return {
        name: words["result.decidingTrick"],
        cards: trick.cards.map(({ card, by }) => {
            const took = by.seat === trick.taker?.seat;
            return {
                seat: by.seat,
                card,
                name: cardName(card),
                player: by.initial,
                typed: by.typed,
                took,
                seal: took ? outcomeSeal(declarerWon) : null,
            };
        }),
    };
}

// The card's own bar already draws the declarer's eyes above, so the course draws none.
function courseOf(table: Table, input: ResultInput): CourseScene | null {
    if (table.series === null) return null;
    return { name: words["result.course"], course: { ...gameCourse(input.course, null), eyes: false } };
}

function cardOf(table: Table): ResultCard {
    return declaredResult(table) === null
        ? { kind: "ramsch", view: ramschResultView(table) as RamschView }
        : { kind: "declared", view: resultView(table) };
}

function chipsOf(card: ResultCard): readonly Chip[] {
    return card.kind === "declared" ? card.view.chips : card.view.chips.map((word) => ({ word, ticked: true }));
}

function sentenceOf(card: ResultCard): string {
    const { word, score } = card.view;
    const game = card.kind === "declared" ? card.view.gameLine : words["game.ramsch"];
    return [word, game, score].join(", ");
}

/** The key under the card or the closing page: „Weiter“, „Neue Serie“ after the series' last game, or who the table waits for; none for a watcher. */
export function weiterKeyOf(table: Table, sentFrom: number | null): WeiterKey | null {
    const bar = weiterBar(table);
    if (bar === null || bar.kind === "wait") return bar;
    return {
        kind: "tap",
        word: seriesOver(table) ? words["table.newSeries"] : words["table.weiter"],
        pressable: bar.again || sentFrom !== table.version,
    };
}

function alwaysOf(table: Table): AlwaysSwitch | null {
    const own = table.chairs.find((chair) => chair.is_mine);
    if (own === undefined || seriesOver(table)) return null;
    return { name: words["table.always"], on: own.continues };
}

/**
 * The result's scene; none while no result stands, while the standings take its place and while a proposal to end the
 * series asks the table. After a refusal the card returns with „Weiter“, where today's page hides it.
 */
export function resultScene(table: Table, input: ResultInput): ResultScene | null {
    if (table.result === null || standingsView(table) !== null || seriesEndProposed(table)) return null;
    const card = cardOf(table);
    const ordinal = table.result.ordinal;
    return {
        name: words["result.cardName"],
        card,
        chips: chipsOf(card),
        deciding: card.kind === "declared" && input.still?.ordinal === ordinal ? decidingOf(input.still) : null,
        course: courseOf(table, input),
        appeared: input.counted === ordinal,
        sentence: sentenceOf(card),
        said: input.said === ordinal,
        weiter: weiterKeyOf(table, input.sentFrom),
        always: alwaysOf(table),
    };
}
