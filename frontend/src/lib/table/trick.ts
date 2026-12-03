import {
    finishedTrickOnTheFelt,
    gameInPlay,
    pileOf,
    playedCards,
    playingOf,
    trickInPile,
    trickOnTheFelt,
    type LaidCard,
    type Pile,
} from "#lib/playView.ts";
import type { MotionSetId } from "#lib/motionSets.ts";
import { SETTLED, type LastTrickMode, type StageState } from "#lib/stage.ts";
import { lieOf, type Lie } from "#lib/takt/land.ts";
import { seedOf } from "#lib/takt/seed.ts";
import { words } from "#lib/words.ts";
import { cardName, type Game, type Playing, type Table } from "../../routes/(start)/tables.ts";

/**
 * What a page knows of the trick besides the table: how the stage paces it, which way the finished one leaves, and the
 * motion set in force, which none while the app or the device asks for no motion.
 */
export interface TrickInput {
    readonly stage: StageState;
    readonly mode: LastTrickMode;
    readonly motion: MotionSetId | undefined;
    /** Whether the person asked to see the last trick. */
    readonly looking: boolean;
}

export const NO_TRICK_INPUT: TrickInput = { stage: SETTLED, mode: "sweep", motion: undefined, looking: false };

/** One card of the trick at its player's side: `name` is the player's, `face` the card's. */
export interface TrickCard extends LaidCard {
    readonly face: string;
}

/** One card of the trick on the felt: how it lies there, and what it is to the viewer and to the trick. */
export interface FeltCard extends TrickCard {
    /**
     * How far the card rests off its slot and how far it is turned off it: the same for every seat and watcher, after
     * a reload and with or without motion.
     */
    readonly lie: Lie;
    /** The viewer's seat laid it. */
    readonly mine: boolean;
    /** It took the finished trick that lies on the felt. */
    readonly takes: boolean;
}

/** The trick on the felt and the tricks each chair has taken, as every viewer reads them. */
export interface TrickScene {
    /** The list's name. */
    readonly name: string;
    /** The cards of the trick, each at its player's side and under that player's name. */
    readonly cards: readonly FeltCard[];
    /** The seed of the game being played, from which every seat draws what a card does on its way alike. */
    readonly seed: string;
    /** The game being played, whose sign stands on the felt; none in a Ramsch. */
    readonly sign: Game | null;
    /** What the felt says while the trick that lies there is the viewer's; none otherwise. */
    readonly forYou: string | null;
    /** What each seat has taken, by seat. */
    readonly piles: ReadonlyMap<number, Pile>;
}

// A trick that glides onto a pile is none of the pile's tricks until the stage settles: the pile's count and rim stand
// as they did while the trick lay on the felt, and `landing` alone names the pile it arrives on.
function pileBeside(seat: number, playing: Playing, stage: StageState, mode: LastTrickMode): Pile {
    const lying: StageState = stage.phase === "gliding" ? { ...stage, phase: "lifting" } : stage;
    return { ...pileOf(seat, playing, lying, mode), landing: pileOf(seat, playing, stage, mode).landing };
}

/** The trick of a game being played or of a Ramsch; none before the first card is due and between hands. */
export function trickScene(table: Table, { stage, mode }: Pick<TrickInput, "stage" | "mode">): TrickScene | null {
    const playing = playingOf(table);
    if (playing === null) return null;
    const mine = table.chairs.find((chair) => chair.is_mine);
    const finished = finishedTrickOnTheFelt(playing, stage, mode);
    const seed = seedOf(table);
    return {
        name: words["play.trick"],
        cards: trickOnTheFelt(table.chairs, playing, stage, mode).map((laid) => ({
            ...laid,
            face: cardName(laid.card),
            lie: lieOf(seed, laid.card),
            mine: laid.seat === mine?.seat,
            takes: laid.seat === finished?.taker_seat,
        })),
        seed,
        sign: gameInPlay(table)?.declaration.game ?? null,
        forYou: mine !== undefined && finished?.taker_seat === mine.seat ? words["play.trickForYou"] : null,
        piles: new Map(table.chairs.map((chair) => [chair.seat, pileBeside(chair.seat, playing, stage, mode)])),
    };
}

/** The last trick as it lies in its taker's pile: the cards in the order they were played, and who took them. */
export interface TrickInPile {
    readonly takerSeat: number;
    /** The taker's name as the felt names the player. */
    readonly taker: string;
    readonly cards: readonly TrickCard[];
}

/** The key that shows the last trick again, and the trick it shows. */
export interface LastTrickScene {
    /** The key's accessible name and the sheet's. */
    readonly name: string;
    /** The key's short word. */
    readonly key: string;
    /** The trick in its taker's pile; none before the first trick is taken, between hands and while a finished one lies on the felt. */
    readonly trick: TrickInPile | null;
    /** The person asked to see it, and there is one to see. */
    readonly shown: boolean;
}

function inPile(table: Table, { stage, mode }: Pick<TrickInput, "stage" | "mode">): TrickInPile | null {
    const playing = playingOf(table);
    const last = playing === null ? null : trickInPile(playing, stage, mode);
    if (last === null) return null;
    const cards = playedCards(table.chairs, last).map((laid) => ({ ...laid, face: cardName(laid.card) }));
    const taker = cards.find(({ seat }) => seat === last.taker_seat) as TrickCard;
    return { takerSeat: last.taker_seat, taker: taker.name, cards };
}

/** The last trick of the table, which every running table carries so that the key stands through the auction. */
export function lastTrickScene(table: Table, input: Pick<TrickInput, "stage" | "mode" | "looking">): LastTrickScene {
    const trick = inPile(table, input);
    return {
        name: words["play.lastTrick"],
        key: words["play.lastTrickKey"],
        trick,
        shown: input.looking && trick !== null,
    };
}
