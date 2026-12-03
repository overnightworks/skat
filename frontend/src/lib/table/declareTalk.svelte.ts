import { pushStage } from "#lib/pushView.ts";
import { declarerStage, togglePicked, type Card, type Game, type Table } from "../../routes/(start)/tables.ts";
import { afterTap, NOTHING_DECLARED, type DeclareTalk, type GameLevel } from "./declaring.ts";

/** What the declarer has done on her page: the Hand step, the game and levels she chose, and the cards she picked. */
export const declareTalk = $state<{ -readonly [Part in keyof DeclareTalk]: DeclareTalk[Part] }>({
    ...NOTHING_DECLARED,
});

/** Nothing chosen and nothing picked, as on a table the page has just opened or left. */
export function resetDeclareTalk(): void {
    Object.assign(declareTalk, NOTHING_DECLARED);
}

/** Hand is a page step: nothing is sent, and a reload returns to the choice. */
export function playHand(): void {
    declareTalk.hand = true;
}

/** Choosing a game clears the levels and keeps Hand. */
export function choose(game: Game): void {
    declareTalk.game = game;
    declareTalk.ticked = [];
}

/** A tap on a level of the chosen game; no game, no level. */
export function tick(level: GameLevel): void {
    if (declareTalk.game !== null) declareTalk.ticked = afterTap(declareTalk.game, declareTalk.ticked, level);
}

/** A tap on a card of the twelve picks it, or puts a picked one back. */
export function pick(card: Card): void {
    declareTalk.picked = togglePicked(declareTalk.picked, card);
}

/**
 * What the declarer chose belongs to its stage and does not outlive it, as a reload does not either: the picked
 * cards to the put-back, whether the declarer's or a Ramsch's, Hand to the choice, the game and its levels to the
 * declaration.
 */
export function settleDeclaring(table: Table): void {
    const stage = declarerStage(table);
    const putsBack = stage === "discarding" || pushStage(table) === "discarding";
    if (!putsBack && declareTalk.picked.length > 0) declareTalk.picked = [];
    if (stage !== "choosing" && declareTalk.hand) declareTalk.hand = false;
    const declaring = stage === "picked" || (stage === "choosing" && declareTalk.hand);
    if (!declaring && declareTalk.game !== null) {
        declareTalk.game = null;
        declareTalk.ticked = [];
    }
}
