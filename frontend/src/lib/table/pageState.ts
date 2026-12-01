import { closedStandings, closedWords } from "#lib/closed.ts";
import { words } from "#lib/words.ts";
import type { Outcome } from "../../routes/(start)/tables.ts";

/** What a page that shows no running table says: it is loading, or says why there is no table to play at. */
export type PageState =
    | { readonly kind: "loading" }
    | { readonly kind: "missing"; readonly heading: string }
    | { readonly kind: "failed"; readonly heading: string; readonly hint: string }
    | { readonly kind: "ended"; readonly heading: string };

/**
 * The state of the page from its load's outcome: none for a running table, for an ended table that finished a game,
 * whose standings today's surface draws, and for a chair another person took, which no load answers.
 */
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

/** Whether a look that draws the whole surface draws the page for this outcome: every state, and a running table. */
export function looksDraw(outcome: Outcome | null): boolean {
    return pageStateOf(outcome) !== null || (outcome?.kind === "table" && outcome.table.ended === null);
}
