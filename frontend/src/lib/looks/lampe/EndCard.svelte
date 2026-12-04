<script lang="ts">
    import type { Snippet } from "svelte";
    import { AiMark } from "overnightworks-design";
    import type { EndCard } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";

    // The standings of a series as a page of the Skatblock: the heading and the games' count, then the ranks top down,
    // the winner's total circled as the block circles its leader. What a page adds below the ranks is the children.
    const { card, heading = "h2", children }: { card: EndCard; heading?: "h1" | "h2"; children?: Snippet } = $props();
</script>

<div class="end-card">
    <header class="end-head">
        <svelte:element this={heading}>{card.heading}</svelte:element>
        <span>{card.sub}</span>
    </header>
    <ol class="end-ranks">
        {#each card.rows as row, index (index)}
            <li class={["rank", row.winner && "win", row.gone && "gone"]} data-seat={row.seat}>
                <span class="place">{row.place}</span>
                <span class="who">
                    <span class="name">{row.name}</span>
                    {#if row.agent}<AiMark />{/if}
                    {#if row.gone}<em>{words["table.seriesGone"]}</em>{/if}
                </span>
                <span class="sum">{row.total}</span>
            </li>
        {/each}
    </ol>
    {@render children?.()}
</div>
