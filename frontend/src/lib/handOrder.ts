import type { Card, Game } from "../routes/(start)/tables.ts";
import { inHandOrder } from "#lib/table/trumps.ts";

// How the picture shows a hand, not a rule of play: the table's game when it is known, null before.
export function inDisplayOrder(cards: readonly Card[], game: Game | null): Card[] {
    return inHandOrder(cards, game);
}
