<script lang="ts">
    import type { Game } from "../../routes/(start)/tables.ts";

    // The mark of a suit game beside a bid value, drawn from the page's suit sprite; nothing for a value no game reaches.
    const { game }: { game: Game | null } = $props();
</script>

{#if game !== null}
    <span class={["suit", game]} aria-hidden="true">
        <svg viewBox="0 0 100 100"><use href={`#suit-${game}`} /></svg>
    </span>
{/if}
