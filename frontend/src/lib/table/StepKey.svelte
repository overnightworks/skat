<script lang="ts">
    import type { Snippet } from "svelte";

    // The key the table waits on: lit with the sheen while it is the step to take, dark and disabled otherwise.
    const { on, onclick, children }: { on: boolean; onclick: () => void; children: Snippet } = $props();
</script>

<button type="button" class="button button-stage" class:turnkey={on} disabled={!on} {onclick}>
    {#if on}
        <span class="sheen" aria-hidden="true"></span>
    {/if}
    {@render children()}
</button>
