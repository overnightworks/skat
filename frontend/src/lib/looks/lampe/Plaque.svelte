<script lang="ts">
    import { Marked } from "overnightworks-design";
    import type { SummaryScene } from "#lib/table/scene.ts";
    import Eyes from "./Eyes.svelte";

    // The running game as the header's summary: its name with the sign of its suit, who plays it, the points the
    // table counts, and what has been said of it. Every line comes from the scene.
    const { summary }: { summary: SummaryScene } = $props();
</script>

{#snippet factor({ text }: { text: string })}<b>{text}</b>{/snippet}

<section
    class={["summary", summary.ramsch !== null && "ramsch"]}
    data-waiting={summary.waitsForSitter !== null || summary.firstCardWait !== null}
>
    <h2 class="game">
        {#if summary.sign !== null}
            <svg class={`sign ${summary.sign}`} viewBox="0 0 100 100" focusable="false" aria-hidden="true">
                <use href={`#suit-${summary.sign}`} />
            </svg>
        {/if}
        <span>{summary.name}</span>
        {#if summary.announcement !== null}
            <small class="announced">{summary.announcement}</small>
        {/if}
    </h2>
    {#if summary.declarer !== null}
        {@const { before, name, after } = summary.declarer}
        <p class="declared">{before}<span>{name}</span>{after}</p>
    {/if}
    {#if summary.stageBid !== null}
        <p>{summary.stageBid}</p>
    {/if}
    {#if summary.points !== null}
        <Eyes sides={summary.points.sides} points={summary.points.points} />
    {/if}
    {#if summary.ramsch !== null}
        {#if summary.ramsch.pushes !== null}
            <p>
                <!-- eslint-disable-next-line @typescript-eslint/no-unnecessary-template-expression -- a bare {summary.ramsch.pushes} compiles to a `?? ""` branch no line can take -->
                {`${summary.ramsch.pushes}`}
                {#if summary.ramsch.factor !== null}
                    <b>{summary.ramsch.factor}</b>
                {/if}
            </p>
        {/if}
        {#if summary.ramsch.acting !== null}
            <p class="acting">{summary.ramsch.acting}</p>
        {/if}
    {/if}
    {#if summary.kontra !== null}
        <p class="said"><Marked parts={summary.kontra} marked={{ factor }} /></p>
    {/if}
    {#if summary.bock !== null}
        <p class="said"><Marked parts={summary.bock} marked={{ factor }} /></p>
    {/if}
    {#if summary.firstCardWait !== null}
        <p class="wait">{summary.firstCardWait}</p>
    {/if}
    {#if summary.waitsForSitter !== null}
        <p class="wait">{summary.waitsForSitter}</p>
    {/if}
</section>
