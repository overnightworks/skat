<script lang="ts">
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import type { SeriesScene } from "#lib/table/scene.ts";

    // The series' count as the key that opens the list of its games, with the games still to come of a Bock round beside
    // it.
    const { series, intents }: { series: SeriesScene; intents: SurfaceIntents } = $props();
</script>

<div class="series-keys">
    {#if series.bock !== null}
        <p class="bock-chip">
            <i class="bockmark" aria-hidden="true">{series.bock.word.slice(0, 1)}</i>
            {series.bock.word}
            <b role="img" aria-label={series.bock.label}>{series.bock.number}</b>
        </p>
    {/if}
    <button
        type="button"
        class="list-key"
        aria-haspopup="dialog"
        aria-label={series.name}
        onclick={intents.series.open}
    >
        <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
            <path
                d="M6 4.5h12a1.5 1.5 0 0 1 1.5 1.5v12a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 18V6A1.5 1.5 0 0 1 6 4.5z"
            />
            <path d="M8.5 9h7M8.5 12.5h7M8.5 16h4" />
        </svg>
        <span>{series.count}</span>
    </button>
</div>
