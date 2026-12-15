<script lang="ts">
    import type { GameLinePart } from "#lib/result.ts";

    // A game's line with the declarer's typed name set in its own element, so the page can tell it from skat's words.
    const { parts }: { parts: readonly GameLinePart[] } = $props();
</script>

{#each parts as part, index (index)}{#if part.typed}<span class="typed-name">
            {part.text}
        </span>{:else}{part.text}{/if}{/each}
