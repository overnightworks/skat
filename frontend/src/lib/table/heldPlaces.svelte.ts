import { untrack } from "svelte";
import type { Place } from "#lib/takt/timeline.ts";
import { includesCard, type Card } from "../../routes/(start)/tables.ts";
import { placeAt } from "./anchors.ts";

/** The cards a look draws held face up as the page shows them now: the viewer's own hand and every hand that lies open. */
export interface HeldCards {
    /** The game the cards are held in; none while none is played. */
    readonly game: string | null;
    /** The cards in the order they are drawn. */
    readonly cards: readonly Card[];
}

/**
 * Where a card stood among the cards held face up before the latest drawing that changed them, the drawing that took
 * the card from them included; nothing for a card no look drew held then, and nothing of another game.
 */
export type HeldPlaceBefore = (card: Card) => Place | undefined;

interface Stood {
    readonly card: Card;
    readonly place: Place;
}

const NOTHING_HELD: HeldCards = { game: null, cards: [] };

const sameCard = (card: Card, other: Card): boolean => includesCard([other], card);

const drawnAlike = (drawn: HeldCards, standing: HeldCards): boolean =>
    drawn.game === standing.game &&
    drawn.cards.length === standing.cards.length &&
    drawn.cards.every((card, at) => sameCard(card, standing.cards[at] as Card));

function placesOf(cards: readonly Card[]): Stood[] {
    return cards.flatMap((card) => {
        const place = placeAt({ role: "held", card });
        return place === undefined ? [] : [{ card, place }];
    });
}

/**
 * The memory of where each held card stood. A card that leaves the held cards is gone from the page in the drawing that
 * takes it, so its place is measured before that drawing: when the page names other held cards than it shows, while a
 * look still shows the ones before. The composition starts it while it initialises, ahead of the look it mounts.
 */
export function heldPlaces(held: () => HeldCards): HeldPlaceBefore {
    let standing = NOTHING_HELD;
    let stood: readonly Stood[] = [];

    $effect.pre(() => {
        const drawn = held();
        if (drawnAlike(drawn, standing)) return;
        const sameGame = drawn.game !== null && drawn.game === standing.game;
        stood = sameGame ? untrack(() => placesOf(standing.cards)) : [];
        standing = drawn;
    });

    return (card) => stood.find((each) => sameCard(each.card, card))?.place;
}
