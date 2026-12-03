import { untrack } from "svelte";
import type { MotionSet } from "#lib/motionSets.ts";
import { gatherTimeline, liftTimeline, type CardTracks } from "#lib/takt/gather.ts";
import { carryOf, landTimeline, type Flight } from "#lib/takt/land.ts";
import type { Place } from "#lib/takt/timeline.ts";
import { includesCard, type Card } from "../../routes/(start)/tables.ts";
import { placeAt, type Anchor } from "./anchors.ts";
import { letGoPlaceOf } from "./letGo.ts";
import { markedAt, playAt, playPartsAt, type Ending } from "./moments.ts";
import type { FeltCard, TrickScene } from "./trick.ts";

/** What the trick's moments read of the page, each as it stands when it is asked. */
export interface TrickReadings {
    /** The trick the scene shows; none while no game is played. */
    readonly trick: () => TrickScene | null;
    /** The cards this page saw played in the running hand; only those land. */
    readonly playedThisHand: () => readonly Card[];
    /** The seat whose card took the finished trick, from when that card lifts until the trick has left the felt. */
    readonly takingSeat: () => number | null;
    /** The seat whose pile the finished trick glides to, while it glides. */
    readonly sweepingTo: () => number | null;
    /** The motion set the stage moves in; none while it shows every table at once. */
    readonly motion: () => MotionSet | undefined;
}

const HELD = { stays: true };
const OWN_HAND: Anchor = { role: "own-hand" };
const slotOf = (seat: number): Anchor => ({ role: "trick-slot", seat });

// A look that marks a moment's anchor has marked the places the moment measures with it.
const measured = (anchor: Anchor): Place => placeAt(anchor) as Place;

function middleOf(places: readonly Place[]): { x: number; y: number } {
    const mean = (along: (place: Place) => number): number =>
        places.reduce((sum, place) => sum + along(place), 0) / places.length;
    return { x: mean(({ x }) => x), y: mean(({ y }) => y) };
}

// A card leaves from where the own hand let it go, else from the own hand when the viewer's seat played it elsewhere,
// else from its chair's hidden cards, face down.
function leavingOf({ card, seat, mine }: FeltCard): Pick<Flight, "from" | "faceDown"> {
    const shown = letGoPlaceOf(card) ?? (mine ? placeAt(OWN_HAND) : undefined);
    return { from: shown ?? placeAt({ role: "backs", seat }), faceDown: shown === undefined };
}

// Starts a moment once a look has marked `anchor`, and no second time while the stage phase that asked for it lasts,
// whether the mark or the phase comes first and whatever takes the mark away and brings it back. The answer ends the
// moment on what it played on, so what a look marks there afterwards plays on undisturbed.
function onceMarked(anchor: Anchor, start: () => Ending | undefined): Ending {
    let end: Ending | undefined;
    let started = false;
    $effect(() => {
        if (started || markedAt(anchor) === undefined) return;
        started = true;
        end = untrack(start);
    });
    return () => {
        end?.();
    };
}

// A card this page saw played is thrown onto its slot once, when a look marks the slot for it. A card a reload or a
// late join finds on the felt, one with no place to leave from and every card while the stage does not move lie at once.
function landings({ trick, playedThisHand, motion }: TrickReadings): void {
    const seen = new WeakSet<object>();

    function land(seed: string, laid: FeltCard): void {
        const set = motion()?.land;
        if (set === undefined || !includesCard(playedThisHand(), laid.card)) return;
        const slot = slotOf(laid.seat);
        const flight = { ...leavingOf(laid), to: measured(slot), carry: carryOf(seed, laid.card, set) };
        const landing = landTimeline(set, flight);
        if (landing !== undefined) playPartsAt(slot, landing.tracks, landing.seconds);
    }

    $effect(() => {
        const lying = trick();
        if (lying === null) return;
        for (const laid of lying.cards) {
            const marked = markedAt(slotOf(laid.seat));
            if (marked === undefined || seen.has(marked)) continue;
            seen.add(marked);
            untrack(() => {
                land(lying.seed, laid);
            });
        }
    });
}

// The card that took a finished trick lifts where it lies and stands lifted until the trick has left the felt. The seat
// alone starts it, so a table that arrives meanwhile lifts nothing again.
function lift({ takingSeat, motion }: TrickReadings): void {
    const lifted = $derived(takingSeat());

    $effect(() => {
        if (lifted === null) return;
        const slot = slotOf(lifted);
        return onceMarked(slot, () => {
            const set = motion()?.trick;
            if (set === undefined) return undefined;
            const { tracks, seconds } = liftTimeline(set, measured(slot));
            return playPartsAt(slot, tracks, seconds, HELD);
        });
    });
}

// The finished trick is gathered onto its taker's pile once the look draws the pile's arriving top card: every card
// moves between where it lies, the middle of the trick and that top card, and the top card appears as the trick
// becomes it. All of it stays until the stage settles.
function gathering({ trick, sweepingTo, motion }: TrickReadings): void {
    const sweptTo = $derived(sweepingTo());

    function gather(top: Anchor): Ending | undefined {
        const set = motion()?.trick;
        if (set === undefined) return undefined;
        const { cards, seed } = trick() as TrickScene;
        const slots = cards.map(({ seat }) => slotOf(seat));
        const lie = slots.map(measured);
        const { tracks, seconds } = gatherTimeline(set, seed, {
            cards: cards.map(({ card, takes }, index) => ({ card, lies: lie[index] as Place, takes })),
            middle: middleOf(lie),
            pile: measured(top),
        });
        const endings = [
            ...slots.map((slot, index) => playPartsAt(slot, tracks.cards[index] as CardTracks, seconds, HELD)),
            playAt(top, tracks.pile, seconds, HELD),
        ];
        return () => {
            for (const end of endings) end();
        };
    }

    $effect(() => {
        if (sweptTo === null) return;
        const top: Anchor = { role: "pile", seat: sweptTo };
        return onceMarked(top, () => gather(top));
    });
}

/**
 * The moments of the trick on a look that marks them: a played card lands, the card that took a finished trick lifts,
 * and the trick is gathered onto its taker's pile. They move what the look draws at rest and draw nothing, so the
 * composition starts them while it initialises, and a look takes part by marking alone.
 */
export function trickMoments(readings: TrickReadings): void {
    landings(readings);
    lift(readings);
    gathering(readings);
}
