<script lang="ts">
    import { closeOnEscape } from "#lib/closeOnEscape.ts";
    import { words } from "#lib/words.ts";
    import LookSwitch from "./LookSwitch.svelte";
    import TwoTapKey from "./TwoTapKey.svelte";

    // The shell of the table's menu on a look that draws the whole surface: its key, and the panel with the rows every
    // table has: standing, while the viewer sits, and the switch back to today's surface. The class names are the
    // look's hooks.
    const { seated, handRuns, onstand }: { seated: boolean; handRuns: boolean; onstand: () => void } = $props();

    let open = $state(false);
    let shell: HTMLDivElement | undefined;
</script>

<svelte:window
    onpointerdown={(event: PointerEvent) => {
        if (!shell?.contains(event.target as Node)) open = false;
    }}
/>

<div class="table-menu" bind:this={shell}>
    <button
        type="button"
        class="menu-key"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={words["table.menu"]}
        onclick={() => {
            open = !open;
        }}
    >
        <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <circle cx="5.5" cy="12" r="1.9" />
            <circle cx="12" cy="12" r="1.9" />
            <circle cx="18.5" cy="12" r="1.9" />
        </svg>
    </button>
    {#if open}
        <div
            class="menu-panel"
            role="dialog"
            aria-label={words["table.menu"]}
            {@attach closeOnEscape(() => (open = false))}
        >
            {#if seated}
                <TwoTapKey
                    class="row stand"
                    idle={words["table.standUp"]}
                    armedWord={words["table.standUpArmed"]}
                    arms={handRuns}
                    onconfirm={() => {
                        open = false;
                        onstand();
                    }}
                />
            {/if}
            <LookSwitch rowClass="row look-switch" />
        </div>
    {/if}
</div>
