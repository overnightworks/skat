import { untrack } from "svelte";
import type { Place } from "#lib/takt/timeline.ts";
import { includesCard, type Card } from "../../routes/(start)/tables.ts";
import { placeAt } from "./anchors.ts";

/**
 * The cards a look draws that a moment may find gone: those held face up, which are the viewer's own hand and every
 * hand that lies open, and the skat's on the felt.
 */
export interface HeldCards {
    /** The game the cards are held in, from its deal on; none while no hand runs. */
    readonly game: string | null;
    /** The cards held face up, in the order they are drawn. */
    readonly cards: readonly Card[];
    /** How many cards of the skat lie on the felt. */
    readonly skat: number;
}

/**
 * Where a card stood among the cards held face up before the latest drawing that changed what is drawn, the drawing
 * that took the card from them included; nothing for a card no look drew held then, and nothing of another game.
 */
export type HeldPlaceBefore = (card: Card) => Place | undefined;

/** Where the cards stood before the latest drawing that changed them: a held card, and a card of the skat by its number. */
export interface PlacesBefore {
    readonly held: HeldPlaceBefore;
    readonly skat: (index: number) => Place | undefined;
}

interface Stood {
    readonly card: Card;
    readonly place: Place;
}

const NOTHING_HELD: HeldCards = { game: null, cards: [], skat: 0 };

const sameCard = (card: Card, other: Card): boolean => includesCard([other], card);

const drawnAlike = (drawn: HeldCards, standing: HeldCards): boolean =>
    drawn.game === standing.game &&
    drawn.skat === standing.skat &&
    drawn.cards.length === standing.cards.length &&
    drawn.cards.every((card, at) => sameCard(card, standing.cards[at] as Card));

function placesOf(cards: readonly Card[]): Stood[] {
    return cards.flatMap((card) => {
        const place = placeAt({ role: "held", card });
        return place === undefined ? [] : [{ card, place }];
    });
}

const skatPlacesOf = (count: number): (Place | undefined)[] =>
    Array.from({ length: count }, (_, index) => placeAt({ role: "skat", index }));

/**
 * The memory of where each held card and each card of the skat stood. A card that leaves is gone from the page in the
 * drawing that takes it, so its place is measured before that drawing: when the page names other cards than it shows,
 * while a look still shows the ones before. A card that moves then is measured where it is drawn, not where it will
 * rest. The composition starts it while it initialises, ahead of the look it mounts.
 */
export function heldPlaces(held: () => HeldCards): PlacesBefore {
    let standing = NOTHING_HELD;
    let stood: readonly Stood[] = [];
    let skatLay: readonly (Place | undefined)[] = [];

    $effect.pre(() => {
        const drawn = held();
        if (drawnAlike(drawn, standing)) return;
        const sameGame = drawn.game !== null && drawn.game === standing.game;
        stood = sameGame ? untrack(() => placesOf(standing.cards)) : [];
        skatLay = sameGame ? untrack(() => skatPlacesOf(standing.skat)) : [];
        standing = drawn;
    });

    return {
        held: (card) => stood.find((each) => sameCard(each.card, card))?.place,
        skat: (index) => skatLay[index],
    };
}
