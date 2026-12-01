<script lang="ts">
    import type { Snippet } from "svelte";

    // The lamp's mark with what this surface says beside it: the look's name, or the auction while one runs. A badge
    // that holds the plaque of the game in play carries no mark.
    const { children, mark = true }: { children: Snippet; mark?: boolean } = $props();
</script>

<div class="badge">
    {#if mark}
        <svg viewBox="0 0 64 64" focusable="false" aria-hidden="true">
            <path d="M32 2v14" fill="none" stroke="currentColor" stroke-width="2" />
            <path d="M14 34c0-10 8-18 18-18s18 8 18 18z" fill="currentColor" />
            <ellipse class="badge-bulb" cx="32" cy="36" rx="6" ry="3" />
            <path class="badge-light" d="M20 38L6 62h52L44 38z" />
        </svg>
    {/if}
    {@render children()}
</div>
