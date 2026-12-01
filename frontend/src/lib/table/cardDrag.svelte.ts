import { dragVerdict } from "#lib/playView.ts";
import { cardLetGo } from "#lib/takt/letGo.ts";
import { placeOf } from "#lib/takt/player.ts";
import { includesCard, type Card } from "../../routes/(start)/tables.ts";

/** What a tap and a drop do with a card: a tap lifts it, or plays it once lifted; a drop plays it, and a refused play is false. */
export interface CardActions {
    tap: (card: Card) => void;
    play: (card: Card) => Promise<boolean>;
}

/** A pointer event on a card's button, whose parent is the slot that follows the pointer. */
export type Press = PointerEvent & { currentTarget: HTMLButtonElement };

const slotOf = (event: { currentTarget: HTMLButtonElement }): HTMLElement =>
    event.currentTarget.parentElement as HTMLElement;

function putBack(slot: HTMLElement): void {
    slot.style.removeProperty("--drag-x");
    slot.style.removeProperty("--drag-y");
}

/** The primary pointer's hold on a card: where it pressed, and what it travelled until it let go. */
function pointerHold() {
    let hold = $state<{ card: Card; startX: number; startY: number } | null>(null);

    const travelOf = (event: Press, from: { startX: number; startY: number }) => ({
        dx: event.clientX - from.startX,
        dy: event.clientY - from.startY,
    });

    return {
        card: (): Card | null => hold?.card ?? null,

        /** Whether the press took hold of `card`. */
        press: (event: Press, card: Card): boolean => {
            if (event.button !== 0 || !event.isPrimary) return false;
            event.currentTarget.setPointerCapture(event.pointerId);
            hold = { card, startX: event.clientX, startY: event.clientY };
            return true;
        },

        move: (event: Press): void => {
            if (hold === null || !event.isPrimary) return;
            const { dx, dy } = travelOf(event, hold);
            slotOf(event).style.setProperty("--drag-x", `${String(dx)}px`);
            slotOf(event).style.setProperty("--drag-y", `${String(dy)}px`);
        },

        letGo: (event: Press): { card: Card; dx: number; dy: number } | null => {
            if (hold === null || !event.isPrimary) return null;
            const taken = { card: hold.card, ...travelOf(event, hold) };
            hold = null;
            return taken;
        },
    };
}

/**
 * The drag of a hand's cards: a card pressed and moved follows the pointer through `--drag-x` and `--drag-y` of its
 * slot, a card moved upward past the threshold plays, and a short move, a cancel, a second finger or the secondary
 * button does not. A card dropped past the threshold stays raised until it leaves `held` or its play is refused, and
 * the click that ends a mouse or pen drag taps nothing. Called while a component initialises.
 */
export function cardDrag(held: () => readonly Card[]) {
    const hold = pointerHold();
    let dropped = $state<Card | null>(null);
    let clickEndsDrag = false;

    $effect(() => {
        if (dropped !== null && !includesCard(held(), dropped)) dropped = null;
    });

    return {
        /** Whether `card` follows the pointer or was dropped and awaits its play. */
        isRaised: (card: Card): boolean => {
            const raised = hold.card() ?? dropped;
            return raised !== null && includesCard([raised], card);
        },

        press: (event: Press, card: Card): void => {
            if (hold.press(event, card)) clickEndsDrag = false;
        },

        move: hold.move,

        cancel: (event: Press): void => {
            const slot = slotOf(event);
            if (hold.letGo(event) !== null) putBack(slot);
        },

        release: async (event: Press, actions: CardActions): Promise<void> => {
            const slot = slotOf(event);
            const taken = hold.letGo(event);
            if (taken === null) return;
            const verdict = dragVerdict(taken, event.currentTarget.offsetHeight);
            // A touch drag sends no click, so only a mouse or pen drag leaves one to swallow.
            clickEndsDrag = verdict !== "tap" && event.pointerType !== "touch";
            if (verdict !== "play") {
                putBack(slot);
                return;
            }
            dropped = taken.card;
            cardLetGo(taken.card, placeOf(slot));
            if (await actions.play(taken.card)) return;
            dropped = null;
            putBack(slot);
        },

        // A card flies from where the hand let it go, so every tap and every drop keeps the place its card stood at.
        tapUnlessDragged: (event: { currentTarget: HTMLButtonElement }, actions: CardActions, card: Card): void => {
            if (!clickEndsDrag) {
                cardLetGo(card, placeOf(slotOf(event)));
                actions.tap(card);
            }
            clickEndsDrag = false;
        },
    };
}
