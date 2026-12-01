import { closedStandings, closedWords } from "#lib/closed.ts";
import { words } from "#lib/words.ts";
import type { Outcome, Table } from "../../routes/(start)/tables.ts";

/** What a page that shows no running table says: it is loading, or says why there is no table to play at. */
export type PageState =
    | { readonly kind: "loading" }
    | { readonly kind: "missing"; readonly heading: string }
    | { readonly kind: "failed"; readonly heading: string; readonly hint: string }
    | { readonly kind: "ended"; readonly heading: string };

/** The state of the page from its load's outcome: none for a table that shows a face of its own. */
export function pageStateOf(outcome: Outcome | null): PageState | null {
    if (outcome === null) return { kind: "loading" };
    switch (outcome.kind) {
        case "missing":
            return { kind: "missing", heading: words["closed.notFound"] };
        case "failed":
            return { kind: "failed", heading: words["table.loadFailed"], hint: words["table.loadFailedHint"] };
        case "taken":
            return null;
        case "table": {
            const { ended } = outcome.table;
            if (ended === null || closedStandings(ended) !== null) return null;
            return { kind: "ended", heading: closedWords(ended) };
        }
    }
}

/** What a look that draws the whole surface draws for an outcome: a running table, or the state of a page without one. */
export type Face =
    { readonly kind: "table"; readonly table: Table } | { readonly kind: "page"; readonly state: PageState };

/**
 * The face of the page for the load's outcome, none for what stays on today's surface: an ended table that finished a
 * game, whose standings it draws, and a chair another person took, which no load answers.
 */
export function faceOf(outcome: Outcome | null): Face | null {
    if (outcome?.kind === "table" && outcome.table.ended === null) return { kind: "table", table: outcome.table };
    const state = pageStateOf(outcome);
    return state === null ? null : { kind: "page", state };
}

/** What the page says aloud once about its state: a heading, with the hint a failed load gives; nothing while it loads. */
export function pageSentence(state: PageState): string | null {
    switch (state.kind) {
        case "loading":
            return null;
        case "failed":
            return `${state.heading}. ${state.hint}`;
        case "missing":
        case "ended":
            return state.heading;
    }
}
