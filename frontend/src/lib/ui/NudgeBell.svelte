<script lang="ts">
    import { nudgeOffer } from "#lib/table/nudgeOffer.svelte.ts";
    import { words } from "#lib/words.ts";
    import Cowbell from "./Cowbell.svelte";
    import type { Nudge } from "../../routes/(start)/nudge.ts";
    import { nudgeSeat } from "../../routes/(start)/nudge.ts";

    // The bell at a chair, for as long as the page offers it there. The nudge's answer is the cowbell over the chair and
    // the line it grumbles, for as long as `grumble` holds a line; a nudge made earlier leaves nothing.
    const {
        id,
        version,
        seat,
        name,
        nudge,
        grumble,
    }: { id: string; version: number; seat: number; name: string; nudge: Nudge | null; grumble: string | null } =
        $props();

    const offeredAt = nudgeOffer(() => ({ version, chairs: [{ seat, nudge }] }));
</script>

{#snippet bell()}
    <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.9"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
    >
        <path d="M6 17V11a6 6 0 0 1 12 0v6l1.5 1.5h-15z" />
        <path d="M10 21.2a2.2 2.2 0 0 0 4 0" />
    </svg>
{/snippet}

{#if nudge !== null && offeredAt(seat)}
    <button
        type="button"
        class="mark bell"
        title={`${name} ${words["table.nudge"]}`}
        aria-label={`${name} ${words["table.nudge"]}`}
        onclick={() => {
            void nudgeSeat(id, version, seat, nudge.nudges);
        }}
    >
        {@render bell()}
    </button>
{/if}

{#if grumble !== null}
    <Cowbell />
    <span class="bubble grumble">
        <span class="dot" aria-hidden="true">{name.slice(0, 1)}</span>
        <span class="said">{grumble}</span>
    </span>
{/if}
