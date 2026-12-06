<script lang="ts">
    import { isSuitGame, type Game } from "../../routes/(start)/tables.ts";

    // The mark of a game beside a bid value: a suit drawn from the page's suit sprite, Grand and Null as the letter the
    // sprite lacks; nothing for a value no game reaches.
    const { game }: { game: Game | null } = $props();
</script>

{#if game !== null}
    <span class={["suit", game]} aria-hidden="true">
        <svg viewBox="0 0 100 100">
            {#if isSuitGame(game)}
                <use href={`#suit-${game}`} />
            {:else}
                <text x="50" y="52" text-anchor="middle" dominant-baseline="central">
                    {game === "grand" ? "G" : "N"}
                </text>
            {/if}
        </svg>
    </span>
{/if}
