import { untrack } from "svelte";
import { seedOf } from "#lib/takt/seed.ts";
import type { Place } from "#lib/takt/timeline.ts";
import { includesCard, type Card, type Table } from "../../routes/(start)/tables.ts";
import { placeAt } from "./anchors.ts";

/**
 * The cards a look draws that a moment may find gone: those held face up, which are the viewer's own hand and every
 * hand that lies open, and the skat's on the felt.
 */
export interface HeldCards {
    /** The game the cards are held in, from its deal on; none while no hand runs. */
    readonly game: string | null;
    /** The viewer's own cards in the order they are drawn; none for a watcher. */
    readonly own: readonly Card[];
    /** The cards of every other hand that lies open, in the order they are drawn. */
    readonly open: readonly Card[];
    /** How many cards of the skat lie on the felt. */
    readonly skat: number;
}

/**
 * The game a table's cards are held in: one and the same from the deal through the declaring to the last trick, and
 * another for the game after it; none while no hand runs.
 */
export const gameDealtAt = (table: Pick<Table, "id" | "series" | "hand">): string | null =>
    table.hand === null ? null : seedOf(table);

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

const NOTHING_HELD: HeldCards = { game: null, own: [], open: [], skat: 0 };

const sameCard = (card: Card, other: Card): boolean => includesCard([other], card);

const sameCards = (cards: readonly Card[], others: readonly Card[]): boolean =>
    cards.length === others.length && cards.every((card, at) => sameCard(card, others[at] as Card));

/** Every card a drawing holds face up, the viewer's own first. */
export const faceUpIn = ({ own, open }: HeldCards): readonly Card[] => [...own, ...open];

/**
 * Whether a drawing shows what the one before it showed: the same cards held in the same order beside the same skat in
 * one game. Between two that do, the memory measures nothing and no moment of the hands has anything to move; the
 * cards a chair holds face down are no part of it.
 */
export const drawnAlike = (drawn: HeldCards, standing: HeldCards): boolean =>
    drawn.game === standing.game &&
    drawn.skat === standing.skat &&
    sameCards(drawn.own, standing.own) &&
    sameCards(drawn.open, standing.open);

/** Whether a drawing shows the game the one before it showed, so that the places measured before it are its cards'. */
export const ofOneGame = (drawn: HeldCards, standing: HeldCards): boolean =>
    drawn.game !== null && drawn.game === standing.game;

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
        const sameGame = ofOneGame(drawn, standing);
        stood = sameGame ? untrack(() => placesOf(faceUpIn(standing))) : [];
        skatLay = sameGame ? untrack(() => skatPlacesOf(standing.skat)) : [];
        standing = drawn;
    });

    return {
        held: (card) => stood.find((each) => sameCard(each.card, card))?.place,
        skat: (index) => skatLay[index],
    };
}
