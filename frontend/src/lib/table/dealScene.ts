import { seriesGameText } from "#lib/series.ts";
import { namedSentence, type NamedSentence } from "#lib/table/namedSentence.ts";
import { PACKETS } from "#lib/takt/deal.ts";
import { SKAT_SIZE } from "#lib/wire.ts";
import { words } from "#lib/words.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import type { ChairPlace, ChairScene } from "./scene.ts";

/** One step of the deal on the felt: what the dealer deals in it, and whether it is being dealt, is dealt or still to come. */
export interface DealStepScene {
    readonly label: string;
    readonly state: "lit" | "done" | "quiet";
}

/** How far the page has dealt the hand it saw dealt, as the stage counts it. */
export interface Dealing {
    /** The step whose packets leave the deck: none until the first has left, one past the last once every step is dealt. */
    readonly step: number | null;
}

/** The deal a page plays, from the hand it saw dealt until its cards lie. */
export interface DealScene {
    /** The chair at whose side the dealer's deck lies on the felt, the dealer's. */
    readonly side: ChairPlace;
    /** The steps of the deal in the order the dealer deals them. */
    readonly steps: readonly DealStepScene[];
    /** What the badge says meanwhile: who gives, none for an empty chair, and the game of the series, none without one. */
    readonly badge: { readonly gives: NamedSentence | null; readonly game: string | null };
}

const STEP_LABELS = PACKETS.map((packet) =>
    packet === "skat" ? `${words["table.sheetSkat"]} ${String(SKAT_SIZE)}` : String(packet),
);

function stateOf(index: number, step: number | null): DealStepScene["state"] {
    if (step === null || index > step) return "quiet";
    return index === step ? "lit" : "done";
}

/**
 * The deal's part of the scene while the page deals the hand it saw dealt, as far as `dealing` says. None while the
 * page deals nothing or nobody gives, which is every table a page finds dealt.
 */
export function dealScene(table: Table, chairs: readonly ChairScene[], dealing: Dealing | null): DealScene | null {
    const dealer = dealing === null ? undefined : chairs.find((chair) => chair.hand?.dealer);
    if (dealing === null || dealer === undefined) return null;
    const name = table.chairs.find((chair) => chair.seat === dealer.seat)?.occupant_name ?? null;
    return {
        side: dealer.place,
        steps: STEP_LABELS.map((label, index) => ({ label, state: stateOf(index, dealing.step) })),
        badge: {
            gives: name === null ? null : namedSentence(words["table.gives"], name),
            game: seriesGameText(table),
        },
    };
}
