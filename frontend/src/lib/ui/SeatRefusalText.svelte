<script lang="ts">
    import { Marked } from "overnightworks-design";

    import type { SeatRefusalLine } from "#lib/seatRefusal.ts";

    // The kit's sentence for a refused chair; its marked word links to the page where she says yes to agents.
    const { line }: { line: SeatRefusalLine } = $props();
</script>

<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the address is the account page the host names, outside this app's routes -->
{#snippet choice({ text }: { text: string })}<a href={line.choiceUrl}>{text}</a>{/snippet}

<Marked parts={line.parts} marked={{ switch: choice }} />
