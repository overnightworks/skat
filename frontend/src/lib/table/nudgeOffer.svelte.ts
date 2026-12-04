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
    // The minute that runs for each chair, with the sight it started at.
    const running = new Map<number, { readonly sight: string; readonly timer: ReturnType<typeof setTimeout> }>();

    const stop = (seat: number): void => {
        clearTimeout(running.get(seat)?.timer);
        running.delete(seat);
        passedFor.delete(seat);
    };

    $effect(() => {
        const table = seen();
        const sights = new Map(table?.chairs.map((chair) => [chair.seat, sightOf(table.version, chair)]));
        for (const [seat, { sight }] of running) if (sights.get(seat) !== sight) stop(seat);
        for (const [seat, sight] of sights) {
            if (running.has(seat)) continue;
            const timer = setTimeout(() => {
                passedFor.set(seat, sight);
            }, ASK_AGAIN_AFTER * MILLISECONDS_PER_SECOND);
            running.set(seat, { sight, timer });
        }
    });

    $effect(() => () => {
        for (const seat of [...running.keys()]) stop(seat);
    });

    return (seat) => {
        const table = seen();
        const chair = table?.chairs.find((each) => each.seat === seat);
        return (
            table !== null && chair?.nudge?.may_nudge === true && passedFor.get(seat) === sightOf(table.version, chair)
        );
    };
}
