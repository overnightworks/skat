import { seriesGameText } from "#lib/series.ts";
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

/**
 * Who gives, as the badge says it: the sentence of the page's language parted at the dealer's name, so a badge short of
 * room shortens the name alone.
 */
export interface GivesScene {
    readonly before: string;
    readonly name: string;
    readonly after: string;
}

/** The deal a page plays, from the hand it saw dealt until its cards lie. */
export interface DealScene {
    /** The chair at whose side the dealer's deck lies on the felt, the dealer's. */
    readonly side: ChairPlace;
    /** The steps of the deal in the order the dealer deals them. */
    readonly steps: readonly DealStepScene[];
    /** What the badge says meanwhile: who gives, none for an empty chair, and the game of the series, none without one. */
    readonly badge: { readonly gives: GivesScene | null; readonly game: string | null };
}

// The sentence that says who gives with its gap left open, parted there: what the page's language says before the
// dealer's name and after it.
const NAME_GAP = "{name}";
const [BEFORE_THE_NAME, AFTER_THE_NAME] = words["table.gives"]({ name: NAME_GAP }).split(NAME_GAP) as [string, string];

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
            gives: name === null ? null : { before: BEFORE_THE_NAME, name, after: AFTER_THE_NAME },
            game: seriesGameText(table),
        },
    };
}
