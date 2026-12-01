<script lang="ts">
    import type { AuctionScene } from "#lib/table/scene.ts";

    // What lies on the felt while the hand is bid: the value that stands, large, with who said it and the duel under
    // it; in its place, the plaque of a hand passed in or of what the table waits for.
    const { auction }: { auction: AuctionScene } = $props();
</script>

{#if auction.running}
    <div class="standing">
        <b class="value">{auction.standing?.value ?? ""}</b>
        {#if auction.standing?.by != null}
            <span class="by">{auction.standing.by}</span>
        {/if}
        {#if auction.duel !== null}
            <p class="duel">{auction.duel}</p>
        {/if}
    </div>
{:else if auction.plaque !== null}
    <div class="plaque" data-kind={auction.plaque.kind}>
        <span class="verdict">{auction.plaque.text}</span>
        {#if auction.plaque.line !== null}
            <span class="line">{auction.plaque.line}</span>
        {/if}
    </div>
{/if}
