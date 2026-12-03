<script lang="ts">
    import { marks } from "#lib/table/anchors.ts";
    import type { SkatScene } from "#lib/table/scene.ts";

    // The skat lies face down on the felt until it is taken. The group is one picture with its name; the cards inside
    // add nothing for a screen reader. Each card marks where it lies and, in it, the back a moment carries.
    const { skat }: { skat: SkatScene } = $props();
</script>

<div class="skat" role="img" aria-label={skat.name}>
    {#each Array.from({ length: skat.count }, (_, index) => index) as index (index)}
        {@const lying = { role: "skat", index } as const}
        <i class="skat-card" aria-hidden="true" {@attach marks(lying)}>
            <i class="skat-back" {@attach marks(lying, "card")}></i>
        </i>
    {/each}
</div>
