<script lang="ts">
    import { bidPartOf } from "#lib/table/auction.ts";
    import { bidSentence } from "#lib/table/bidChoice.svelte.ts";
    import BidControl from "#lib/table/BidControl.svelte";
    import { auctionIntents } from "#lib/table/intents.ts";
    import type { Table } from "../../routes/(start)/tables.ts";

    // Today's surface composes the shared bid control as it is and says a plan taken back through a live region of its
    // own, which stands in the bar before a word enters it, so a reader hears the word.
    const { table }: { table: Table } = $props();

    const part = $derived(bidPartOf(table));
</script>

<BidControl {part} auction={auctionIntents(table)} />
{#if part.bar !== null}
    <p class="sr-only" role="status">{bidSentence()}</p>
{/if}
