import type { Thinking } from "./scene.ts";

const MILLISECONDS_PER_SECOND = 1000;

/**
 * Whether the mark of an agent's thinking still shows at its chair. The server reads the seconds the thinking has left
 * from its own clock for every answer, and the page only counts them down from the answer that brought them, so no
 * viewer's clock decides how long the mark shows and no timer of the server has to end it.
 */
export class ThinkingMark {
    shows = $state(false);
    #counted: Thinking | null = null;
    #timer: ReturnType<typeof setTimeout> | undefined;

    /**
     * Takes in the running turn the newest answer states, none when it states none. A statement not yet counted starts
     * the count at its own seconds, the same seconds as the last one's too; the statement being counted, taken again as
     * a chair is drawn again from one answer, counts on.
     */
    take(stated: Thinking | null): void {
        if (stated === this.#counted) return;
        this.stop();
        this.#counted = stated;
        this.shows = stated !== null;
        if (stated === null) return;
        this.#timer = setTimeout(() => {
            this.shows = false;
        }, stated.thinking_seconds_left * MILLISECONDS_PER_SECOND);
    }

    /** Counts no further, as when the chair leaves the page. */
    stop(): void {
        clearTimeout(this.#timer);
    }
}
