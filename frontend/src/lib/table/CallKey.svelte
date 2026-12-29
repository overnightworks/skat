<script lang="ts">
    import { onMount } from "svelte";
    import { browserCallHost, callStartAddress, readCallOrigin } from "#lib/callFrame.ts";
    import { words } from "#lib/words.ts";
    import { call } from "./call.svelte.ts";

    // The Anruf key of a seated person, which both surfaces mount. It stands only where the call app's origin is
    // configured, and not inside a call, which already is one. A watcher's page reads the origin too, so the key stands
    // as soon as she sits.
    const { tableId, seated }: { tableId: string; seated: boolean } = $props();

    let callOrigin: string | null = $state(null);
    onMount(() => {
        if (call.framed) return;
        void readCallOrigin(browserCallHost().fetch.bind(browserCallHost())).then((origin) => {
            callOrigin = origin;
        });
    });
</script>

{#if seated && callOrigin !== null}
    <a class="call-key" href={callStartAddress(callOrigin, tableId)} target="_blank" rel="noopener external">
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <rect x="3" y="6.5" width="12" height="11" rx="2.5" />
            <path d="m15 11 6-3.5v9L15 13z" />
        </svg>
        <span class="word">{`${words["table.call"]}`}</span>
    </a>
{/if}
