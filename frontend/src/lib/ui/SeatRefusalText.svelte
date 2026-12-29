<script lang="ts">
    import { Marked } from "overnightworks-design";

    import type { SeatRefusalLine } from "#lib/seatRefusal.ts";

    // The kit's sentence for a refused chair; its marked word links to the page where she says yes to agents.
    const { line }: { line: SeatRefusalLine } = $props();
</script>

{#snippet choice({ text }: { text: string })}<a href={line.choiceUrl} rel="external">{text}</a>{/snippet}

<Marked parts={line.parts} marked={{ switch: choice }} />
