import { SvelteMap } from "svelte/reactivity";
import { ASK_AGAIN_AFTER } from "#lib/wire.ts";
import type { Chair, Table } from "../../routes/(start)/tables.ts";

const MILLISECONDS_PER_SECOND = 1000;

/** What the bell's minute reads of a table: its version and, of each chair, its seat and what the table says of nudging it. */
export interface NudgeSight extends Pick<Table, "version"> {
    readonly chairs: readonly Pick<Chair, "seat" | "nudge">[];
}

// A chair as the minute sees it: the version it stands at and how often it was nudged there.
const sightOf = (version: number, { nudge }: Pick<Chair, "nudge">): string =>
    `${String(version)}:${String(nudge?.nudges)}`;

// Every chair of the table as the minute sees it; none on a page that shows no table.
const sightsOf = (table: NudgeSight | null): { readonly seat: number; readonly sight: string }[] =>
    table === null ? [] : table.chairs.map((chair) => ({ seat: chair.seat, sight: sightOf(table.version, chair) }));

// The minute that runs for a chair, with the sight it started at.
interface Minute {
    readonly seat: number;
    readonly sight: string;
    readonly timer: ReturnType<typeof setTimeout>;
}

/**
 * The bell this page offers at a chair, asked by the chair's seat. It is offered ASK_AGAIN_AFTER after the page first
 * saw the chair at a version with a number of nudges, and the chair's minute starts anew whenever either changes; a
 * page that saw it late offers it late, and the server decides whether its minute has passed. A chair nobody has to
 * nudge has no nudge and no bell, and a viewer who may not nudge is offered none. A table seen again after none starts
 * every minute anew.
 */
export function nudgeOffer(seen: () => NudgeSight | null): (seat: number) => boolean {
    // The sight each chair's minute has passed for.
    const passedFor = new SvelteMap<number, string>();
    // Kept apart from the state, so the effect that starts the minutes reads nothing it writes.
    let running: readonly Minute[] = [];

    const stop = (ended: readonly Minute[]): void => {
        for (const { seat, timer } of ended) {
            clearTimeout(timer);
            passedFor.delete(seat);
        }
    };

    $effect(() => {
        const sights = sightsOf(seen());
        const stands = ({ seat, sight }: Minute): boolean =>
            sights.some((each) => each.seat === seat && each.sight === sight);
        stop(running.filter((minute) => !stands(minute)));
        const kept = running.filter(stands);
        const started = sights
            .filter(({ seat }) => !kept.some((minute) => minute.seat === seat))
            .map(({ seat, sight }) => ({
                seat,
                sight,
                timer: setTimeout(() => {
                    passedFor.set(seat, sight);
                }, ASK_AGAIN_AFTER * MILLISECONDS_PER_SECOND),
            }));
        running = [...kept, ...started];
    });

    $effect(() => () => {
        stop(running);
        running = [];
    });

    return (seat) => {
        const table = seen();
        const chair = table?.chairs.find((each) => each.seat === seat);
        return (
            table !== null && chair?.nudge?.may_nudge === true && passedFor.get(seat) === sightOf(table.version, chair)
        );
    };
}
