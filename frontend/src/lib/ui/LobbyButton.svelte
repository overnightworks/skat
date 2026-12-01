<script lang="ts">
    import { words } from "#lib/words.ts";
    import { lobbyKey } from "#lib/table/lobbyKey.svelte.ts";

    /** The number of the person's other tables that wait for him. */
    const { attention }: { attention: number } = $props();

    const key = $derived(lobbyKey(attention));
</script>

<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the scene resolves the destination in lib/table/lobbyKey -->
<a class="lobby" href={key.href} title={words["table.lobby"]} aria-label={key.name}>
    <span class="lobby-face button-glass">
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2.4"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <path d="M14.5 5.5 8 12l6.5 6.5" />
        </svg>
        <span class="lobby-word">{words["table.lobby"]}</span>
        {#if key.mark !== null}
            <span class="lobby-badge" aria-hidden="true">{key.mark}</span>
        {/if}
    </span>
</a>
