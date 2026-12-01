<script lang="ts">
    import type { SkatScene } from "#lib/table/scene.ts";
    import CardBack from "#lib/ui/CardBack.svelte";

    // The skat lies face down in the middle of the felt until it is taken. The group is one picture with its name; the
    // cards inside add nothing for a screen reader.
    const { skat }: { skat: SkatScene } = $props();
</script>

<div class="skat" role="img" aria-label={skat.name}>
    {#each Array.from({ length: skat.count }, (_, index) => index) as card (card)}
        <span class="skat-card" aria-hidden="true"><CardBack /></span>
    {/each}
</div>
