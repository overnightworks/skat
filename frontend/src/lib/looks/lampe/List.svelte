<script lang="ts">
    import type { ListIntents } from "#lib/table/intents.ts";
    import type { BlockPanel, SheetPanel } from "#lib/table/scene.ts";
    import Block from "./Block.svelte";
    import Sheet from "./Sheet.svelte";

    // The list of a series' games as a dialog: its Skatblock, and a game opened from it in place of the block. The dialog
    // closes on Escape and on a tap beside it. An ended table's block lies on its page, so its dialog holds a game alone.
    const {
        name,
        panel,
        intents,
    }: {
        name: string;
        panel: BlockPanel | SheetPanel | null;
        intents: ListIntents;
    } = $props();

    let dialog: HTMLDialogElement | undefined = $state();

    $effect(() => {
        if (dialog === undefined) return;
        if (panel !== null && !dialog.open) dialog.showModal();
        else if (panel === null && dialog.open) dialog.close();
    });
</script>

<dialog
    bind:this={dialog}
    class="series-list"
    aria-label={name}
    onclose={intents.series.close}
    onclick={(event) => {
        if (event.target === dialog) dialog.close();
    }}
>
    {#if panel?.kind === "block"}
        <Block {panel} onopengame={intents.series.openGame} onclose={intents.series.close} />
    {:else if panel?.kind === "sheet"}
        <Sheet sheet={panel} {intents} />
    {/if}
</dialog>
