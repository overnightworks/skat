import { loadKitWords } from "overnightworks-design/words";
import { mount, unmount } from "svelte";
import { page as screen } from "vitest/browser";
import { changeSetting } from "#lib/settings.svelte.ts";
import { language } from "#lib/words.ts";
import { loadWords } from "#lib/words/index.ts";
// The layout's own sheets: importing it loads the page's real CSS.
import "../routes/+layout.svelte";
import TablePage from "../routes/(start)/t/[id]/+page.svelte";
import { page } from "./appState.ts";
import { WirePlayer, type Transcript } from "./wirePlayer.ts";

export type Viewport = { width: number; height: number };

/** A table page on the new look at `viewport`, wired to the server that replays `transcript`; the first stage has begun. */
export async function openTable(transcript: Transcript, viewport: Viewport) {
    await screen.viewport(viewport.width, viewport.height);
    changeSetting("newLook", true);
    page.params.id = transcript.table;
    const player = new WirePlayer(transcript);
    const target = document.body.appendChild(document.createElement("div"));
    const table = mount(TablePage, {
        target,
        props: {
            data: { kitWords: await loadKitWords(language), words: await loadWords(language) },
            params: { id: transcript.table },
            form: null,
        },
    });
    await player.advance();
    return {
        player,
        close: () => {
            void unmount(table);
            target.remove();
        },
    };
}
