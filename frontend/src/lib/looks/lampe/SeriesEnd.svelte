<script lang="ts">
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import NextSeries from "#lib/table/NextSeries.svelte";
    import type { SeriesEndScene } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";
    import EndCard from "./EndCard.svelte";

    // The end of a series as the Skatblock's closing page on the felt: the standings on paper with the next series
    // under them, and in a group of their own the keys that go on, so „Ändern“ stands apart from „Neue Serie“ and
    // „Aufhören“. The look decides nothing: the ranks, the keys and the clock come from the scene, and the page holds
    // no live region because the table says the end once through its announcement.
    const { end, intents }: { end: SeriesEndScene; intents: Pick<SurfaceIntents, "seriesEnd" | "weiter"> } = $props();
</script>

<section class="series-end" aria-label={end.heading}>
    <EndCard card={end}>
        <NextSeries next={end.next} intents={intents.seriesEnd.next} />
    </EndCard>
    <div class="end-keys" role="group" aria-label={words["table.nextSeries"]}>
        {#if end.watching}
            <p class="watching">
                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                    <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" />
                    <circle cx="12" cy="12" r="3" />
                </svg>
                <span>{words["table.watchingOnly"]}</span>
            </p>
        {:else if end.weiter?.kind === "tap"}
            {@const weiter = end.weiter}
            <button type="button" class="weiter" disabled={!weiter.pressable} onclick={intents.weiter}>
                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7" /></svg>
                <!-- eslint-disable-next-line @typescript-eslint/no-unnecessary-template-expression -- a bare {weiter.word} compiles to a `?? ""` branch no word can take -->
                {`${weiter.word}`}
            </button>
        {:else if end.weiter?.kind === "wait"}
            <p class="waiting">
                <span>{end.weiter.text}</span>
                <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
            </p>
        {/if}
        {#if end.stop !== null}
            <button type="button" class="stop" disabled={!end.stop.pressable} onclick={intents.seriesEnd.stop}>
                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                    <path d="M4.5 4v16M4.5 13.5h8.5v6.5" />
                    <path d="M18.5 15V4M15 7.5l3.5-3.5L22 7.5" />
                </svg>
                <!-- eslint-disable-next-line @typescript-eslint/no-unnecessary-template-expression -- a bare {words[key]} compiles to a `?? ""` branch no word can take -->
                {`${words["table.stopPlaying"]}`}
            </button>
        {/if}
    </div>
</section>
