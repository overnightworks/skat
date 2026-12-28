<script lang="ts">
    import type { Snippet } from "svelte";

    // A mark with what this surface says beside it: the lamp beside the look's name or the auction while one runs,
    // and the dealer's deck beside who gives while the page deals. A badge that holds the plaque of the game in play
    // carries no mark.
    const { children, mark = "lamp" }: { children: Snippet; mark?: "lamp" | "deck" | null } = $props();
</script>

<div class="badge">
    {#if mark === "lamp"}
        <svg viewBox="0 0 64 64" focusable="false" aria-hidden="true">
            <path d="M32 2v14" fill="none" stroke="currentColor" stroke-width="2" />
            <path d="M14 34c0-10 8-18 18-18s18 8 18 18z" fill="currentColor" />
            <ellipse class="badge-bulb" cx="32" cy="36" rx="6" ry="3" />
            <path class="badge-light" d="M20 38L6 62h52L44 38z" />
        </svg>
    {:else if mark === "deck"}
        <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
            <rect x="5" y="5" width="11" height="15" rx="2" fill="currentColor" opacity="0.55" />
            <rect x="8" y="3" width="11" height="15" rx="2" fill="currentColor" />
        </svg>
    {/if}
    {@render children()}
</div>
