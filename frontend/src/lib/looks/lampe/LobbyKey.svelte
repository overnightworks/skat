<script lang="ts">
    import type { LobbyKey } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";

    // The key that takes the person home, which every state of the page keeps in reach outside a call.
    const { lobby }: { lobby: LobbyKey } = $props();
</script>

<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- the scene resolves the destination in lib/table/lobbyKey -->
<a class="lobby-key" href={lobby.href} aria-label={lobby.name}>
    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
        <path d="M14.5 5.5 8 12l6.5 6.5" />
    </svg>
    <span aria-hidden="true">{words["table.lobby"]}</span>
    {#if lobby.mark !== null}
        <b aria-hidden="true">{lobby.mark}</b>
    {/if}
</a>
