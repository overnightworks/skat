import { seriesGameText } from "#lib/series.ts";
import { PACKETS } from "#lib/takt/deal.ts";
import { words } from "#lib/words.ts";
import { SKAT_SIZE, type Table } from "../../routes/(start)/tables.ts";
import type { ChairPlace, ChairScene } from "./scene.ts";

/** One step of the deal on the felt: what the dealer deals in it, and whether it is being dealt, is dealt or still to come. */
export interface DealStepScene {
    readonly label: string;
    readonly state: "lit" | "done" | "quiet";
}

/** The deal a page plays, from the hand it saw dealt until its cards lie. */
export interface DealScene {
    /** The chair at whose side the dealer's deck lies on the felt, the dealer's. */
    readonly side: ChairPlace;
    /** The steps of the deal in the order the dealer deals them. */
    readonly steps: readonly DealStepScene[];
    /** What the badge says meanwhile: who gives, none for an empty chair, and the game of the series, none without one. */
    readonly badge: { readonly gives: string | null; readonly game: string | null };
}

const STEP_LABELS = PACKETS.map((packet) =>
    packet === "skat" ? `${words["table.sheetSkat"]} ${String(SKAT_SIZE)}` : String(packet),
);

function stateOf(index: number, step: number): DealStepScene["state"] {
    if (index === step) return "lit";
    return index < step ? "done" : "quiet";
}

/**
 * The deal's part of the scene while the page deals the hand it saw dealt: `step` is the step the stage deals, as it
 * counts them. None while the page deals nothing or nobody gives, which is every table a page finds dealt.
 */
export function dealScene(table: Table, chairs: readonly ChairScene[], step: number | null): DealScene | null {
    const dealer = step === null ? undefined : chairs.find((chair) => chair.hand?.dealer);
    if (step === null || dealer === undefined) return null;
    const name = table.chairs.find((chair) => chair.seat === dealer.seat)?.occupant_name ?? null;
    return {
        side: dealer.place,
        steps: STEP_LABELS.map((label, index) => ({ label, state: stateOf(index, step) })),
        badge: { gives: name === null ? null : words["table.gives"]({ name }), game: seriesGameText(table) },
    };
}
