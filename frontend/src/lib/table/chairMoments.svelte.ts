import { untrack } from "svelte";
import { stampBetween } from "#lib/cues.ts";
import type { MotionSet } from "#lib/motionSets.ts";
import type { Playing } from "#lib/takt/player.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { boxAt, partAt, type Anchor } from "./anchors.ts";
import { joltsOf, movedOf, type ChairMomentSpec, type ChairMomentSpecs, type Shake, type Shaken } from "./animation.ts";
import { playAt, playPartsAt, type Ending } from "./moments.ts";
import type { ChairScene } from "./scene.ts";

/** What the chairs' moments read of the page, each as it stands when it is asked. */
export interface ChairMomentReadings {
    /** The look's spec of each chair moment. */
    readonly specs: ChairMomentSpecs;
    /** The table the page shows; none on a page that shows no table. */
    readonly table: () => Table | null;
    /** The chairs as the page draws them, each with the line it grumbles while its cowbell rings. */
    readonly chairs: () => readonly Pick<ChairScene, "seat" | "grumble">[];
    /** How often a coaster was tapped at this table. */
    readonly coasterTaps: () => number;
    /** The motion set the stage moves in; none while it shows every table at once. */
    readonly motion: () => MotionSet | undefined;
    /** Buzzes the device for a word said now; the vibration port times the buzz and follows its setting. */
    readonly buzz: () => void;
}

const TABLE: Anchor = { role: "table" };
const chairAt = (seat: number): Anchor => ({ role: "chair", seat });
const heightOf = (drawn: Element | undefined): number | undefined => drawn?.getBoundingClientRect().height;
const added = ({ startsAfter }: Shake): Playing => ({ startsAfter, composite: "add" });

// Plays `spec` in `set` on what a look marks: its slam and its swing on the parts at the chair the moment is `about`,
// and each jolt as a play that adds, on the table, on that chair, and on the coaster at each of `seats`, which hops by
// its own height. A moment about no chair moves no part and shakes no chair. Every place is measured before any part
// moves, so the page lays the table out once for a moment however many parts it moves.
function play(spec: ChairMomentSpec, set: MotionSet, about: number | null, seats: readonly number[]): Ending[] {
    const chair = about === null ? undefined : chairAt(about);
    const heights = {
        cowbell: heightOf(chair && partAt(chair, "cowbell")),
        table: boxAt(TABLE)?.height,
        seat: chair && boxAt(chair)?.height,
    };
    const coasters = seats.map((seat) => ({ seat, height: heightOf(partAt(chairAt(seat), "coaster")) }));
    const { tracks, seconds } = movedOf(spec, heights, set);
    const moved = chair === undefined || seconds === 0 ? [] : [playPartsAt(chair, tracks, seconds)];
    const places: Partial<Record<Shaken, Anchor>> = { table: TABLE, seat: chair };
    const shaken = joltsOf(spec, heights, set).map((jolt) =>
        // A jolt is compiled only on a place measured here, which is one of these two.
        playAt(places[jolt.on] as Anchor, jolt.track, jolt.seconds, added(jolt)),
    );
    const hopped = coasters.flatMap(({ seat, height }) =>
        joltsOf(spec, { coasters: height }, set).map((jolt) =>
            playPartsAt(chairAt(seat), { coaster: jolt.track }, jolt.seconds, added(jolt)),
        ),
    );
    return [...moved, ...shaken, ...hopped];
}

const rest = (playing: Ending[]): void => {
    for (const end of playing.splice(0)) end();
};

// The seat that said the word an update brought; none for an update that brought none, and for a page that has no
// table before it.
function sayerBetween(previous: Table | undefined, next: Table): number | null {
    if (stampBetween(previous, next) === null) return null;
    return next.hand?.playing?.kontra?.said.at(-1)?.seat ?? null;
}

const wordStands = (table: Table): boolean => (table.hand?.playing?.kontra?.said.length ?? 0) > 0;

const ringingSeats = (readings: ChairMomentReadings): number[] =>
    readings
        .chairs()
        .filter(({ grumble }) => grumble !== null)
        .map(({ seat }) => seat);

const seatsOf = (readings: ChairMomentReadings): number[] => untrack(readings.chairs).map(({ seat }) => seat);

// A word said slams its stamp down at the sayer's chair, jolts the table and buzzes the device.
function wordMoments(readings: ChairMomentReadings): void {
    // The table the page showed last, and the seat whose word waits for the look to mark its stamp.
    let shown: Table | undefined;
    let slamsAt: number | null = null;
    // What the words of the running hand play, until no word of it stands any more.
    const slams: Ending[] = [];

    $effect(() => {
        const table = readings.table();
        const set = readings.motion();
        const before = shown;
        shown = table ?? undefined;
        if (table !== null && table !== before) {
            slamsAt = sayerBetween(before, table);
            if (slamsAt !== null) untrack(readings.buzz);
            if (!wordStands(table)) rest(slams);
        }
        if (set === undefined) {
            slamsAt = null;
            rest(slams);
            return;
        }
        if (slamsAt === null || partAt(chairAt(slamsAt), "stamp") === undefined) return;
        const sayer = slamsAt;
        slamsAt = null;
        slams.push(...untrack(() => play(readings.specs.slam, set, sayer, seatsOf(readings))));
    });
}

// A ring swings the cowbell in over its chair and shakes the chair.
function ringMoments(readings: ChairMomentReadings): void {
    // The chairs whose ring is over for this page while it lasts: it rang when the moments were started, or it was
    // played or stood still since. A ring's swing plays until the ring ends.
    let rung: readonly number[] = untrack(() => ringingSeats(readings));
    let swings: { readonly seat: number; readonly endings: Ending[] }[] = [];

    $effect(() => {
        const set = readings.motion();
        const ringing = ringingSeats(readings);
        const over = swings.filter(({ seat }) => set === undefined || !ringing.includes(seat));
        for (const { endings } of over) rest(endings);
        swings = swings.filter((swing) => !over.includes(swing));
        rung = rung.filter((seat) => ringing.includes(seat));
        for (const seat of ringing) {
            if (rung.includes(seat)) continue;
            if (set !== undefined && partAt(chairAt(seat), "cowbell") === undefined) continue;
            rung = [...rung, seat];
            if (set !== undefined)
                swings.push({ seat, endings: untrack(() => play(readings.specs.swing, set, seat, seatsOf(readings))) });
        }
    });
}

// A tap on a coaster hops every coaster.
function tapMoments(readings: ChairMomentReadings): void {
    let taps = untrack(readings.coasterTaps);
    // A hop is over a moment after its tap, so only the latest tap's is kept to be let rest.
    let hops: Ending[] = [];

    $effect(() => {
        const count = readings.coasterTaps();
        const set = readings.motion();
        const tapped = count > taps;
        taps = count;
        if (set === undefined) rest(hops);
        else if (tapped) hops = untrack(() => play(readings.specs.hop, set, null, seatsOf(readings)));
    });
}

/**
 * The moments at the chairs of a look that marks their parts, each played once on a page that saw it arrive, in the
 * set the stage moves in: a word said slams its stamp down at the sayer's chair and jolts the table, a ring swings the
 * cowbell in over its chair and shakes the chair, and a tap on a coaster hops every coaster. They move what the look
 * draws and draw nothing: the stamp, the cowbell and the coasters stand as the scene holds them.
 *
 * A word buzzes the device as it arrives, with a set or without. What was there when the moments were started, as
 * after a reload, a late join or a look switch, plays nothing and buzzes nothing. A stamp and a cowbell are played as
 * the look marks them; on a stage that does not move then, which a hidden window is, each part stands still at once and
 * nothing plays late. When the stage stops moving, what still plays rests.
 */
export function chairMoments(readings: ChairMomentReadings): void {
    wordMoments(readings);
    ringMoments(readings);
    tapMoments(readings);
}
