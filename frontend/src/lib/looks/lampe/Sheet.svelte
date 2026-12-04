<script lang="ts">
    import type { ListIntents } from "#lib/table/intents.ts";
    import type { SheetPanel } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";
    import Course from "./Course.svelte";

    // One game of the list opened in the list's own panel: its row and the way back above, then its course, which is
    // all that scrolls.
    const { sheet, intents }: { sheet: SheetPanel; intents: ListIntents } = $props();
    const game = $derived(sheet.game);
</script>

<div class="game-sheet" role="group" aria-label={sheet.name}>
    <div class="sheet-head">
        <button type="button" class="sheet-back" aria-label={words["table.sheetBack"]} onclick={intents.series.back}>
            <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                <path d="M14.5 5.5 8 12l6.5 6.5" />
            </svg>
        </button>
        <span class="sheet-game">
            <span class="nr">{game.number}</span>
            <span class="dot" data-seat={game.subjectSeat} aria-hidden="true">{game.initial}</span>
            <span class="txt">
                <b>{game.name}</b>
                {#if game.line !== null}<small>{game.line}</small>{/if}
            </span>
            <span class="val">{game.value}</span>
            <span class="gain" class:minus={game.lost}>{game.gain}</span>
        </span>
    </div>
    <Course course={sheet} />
</div>
