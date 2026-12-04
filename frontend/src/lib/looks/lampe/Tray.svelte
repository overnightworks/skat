<script lang="ts">
    import AnchoredPanel from "#lib/table/AnchoredPanel.svelte";
    import type { AnimationSpec } from "#lib/table/animation.ts";
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import type { Emote, TrayKey } from "#lib/table/scene.ts";
    import { shapesDrawn } from "#lib/table/shapes.ts";
    import { words } from "#lib/words.ts";

    // The key in the near row beside the last trick's, and the tray it opens over the hand: one beer coaster per emote,
    // each drawn from its spec's shapes as it will lie and named by its word. Anyone at the table throws, a watcher
    // too. A throw closes the tray, as Escape and a tap beside it do, and the key has the focus again.
    const {
        tray,
        specs,
        intents,
    }: {
        tray: readonly TrayKey[];
        specs: Readonly<Record<Emote, AnimationSpec>>;
        intents: Pick<SurfaceIntents, "tap">;
    } = $props();

    // Three coasters a row with the tray's own padding, at the width of the blessed picture's picker.
    const TRAY_WIDTH = 236;

    let key: HTMLButtonElement | undefined = $state();
    let open = $state(false);
</script>

<button
    type="button"
    class="tray-key"
    aria-label={words["table.reactions"]}
    title={words["table.reactions"]}
    aria-expanded={open}
    bind:this={key}
    onclick={() => {
        open = !open;
    }}
>
    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
        <circle cx="12" cy="12" r="9.2" stroke-dasharray="2.2 1.4" />
        <circle cx="12" cy="12" r="5.6" />
        <path d="M10 11.5l1.5 1.5 3-3" />
    </svg>
</button>
<AnchoredPanel anchor={key} bind:open side="above" width={TRAY_WIDTH} title={words["table.reactions"]} bare>
    <div class="tray" role="group" aria-label={words["table.reactionTray"]}>
        {#each tray as { emote, word } (emote)}
            <button
                type="button"
                aria-label={word}
                data-reaction={emote}
                onclick={() => {
                    open = false;
                    intents.tap(emote);
                }}
            >
                <svg focusable="false" aria-hidden="true" {@attach shapesDrawn(specs[emote].shapes, { word })}></svg>
            </button>
        {/each}
    </div>
</AnchoredPanel>
