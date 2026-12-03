<script lang="ts">
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import type { BlockPanel, SeriesScene } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";
    import Sheet from "./Sheet.svelte";

    // The series as a Skatblock on squared paper: the games in the order played, each running total in its player's
    // column, the leader circled. A tap on a game opens its sheet in place of the block. The dialog closes on Escape and
    // on a tap beside it.
    const { series, intents }: { series: SeriesScene; intents: SurfaceIntents } = $props();

    let dialog: HTMLDialogElement | undefined = $state();
    const panel = $derived(series.panel);

    $effect(() => {
        if (dialog === undefined) return;
        if (panel !== null && !dialog.open) dialog.showModal();
        else if (panel === null && dialog.open) dialog.close();
    });
</script>

{#snippet block(shown: BlockPanel)}
    <div class="block">
        <header class="block-head">
            <b>{words["table.landmark"]}</b>
            {#if shown.title !== null}<span>{shown.title}</span>{/if}
            <button type="button" class="block-close" aria-label={words["rules.close"]} onclick={intents.series.close}>
                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                    <path d="M6 6l12 12M18 6L6 18" />
                </svg>
            </button>
        </header>
        {#if shown.block !== null && shown.block.rows.length > 0}
            {@const sums = shown.block}
            <div class="block-paper">
                <table>
                    <thead>
                        <tr>
                            <th scope="col">#</th>
                            <th scope="col">{words["table.seriesListTitle"]}</th>
                            {#each sums.columns as column (column.name)}
                                <th scope="col">{column.name}</th>
                            {/each}
                        </tr>
                    </thead>
                    <tbody>
                        {#each sums.rows as row (row.game.number)}
                            <tr class:ramsch={row.game.game === null}>
                                <td class="nr">
                                    {#if row.bock}
                                        <i class="bockmark" role="img" aria-label={words["rules.chipBock"]}>
                                            {words["rules.chipBock"].slice(0, 1)}
                                        </i>
                                    {/if}
                                    <span>{row.game.number}</span>
                                </td>
                                <td class="gm">
                                    <button
                                        type="button"
                                        onclick={() => {
                                            intents.series.openGame(row.game.number);
                                        }}
                                    >
                                        {row.game.game === null ? row.game.name : row.game.line}
                                        <small>{row.game.gain}</small>
                                    </button>
                                </td>
                                {#each row.cells as cell, index (index)}
                                    <td class={["total", cell !== null && "written", cell?.negative === true && "neg"]}>
                                        {cell?.total ?? ""}
                                    </td>
                                {/each}
                            </tr>
                        {/each}
                    </tbody>
                    <tfoot>
                        <tr>
                            <td></td>
                            <th scope="row">{words["series.blockTotal"]}</th>
                            {#each sums.foot as foot, index (index)}
                                <td class={["total", foot.negative && "neg", foot.leads && "lead"]}>{foot.total}</td>
                            {/each}
                        </tr>
                    </tfoot>
                </table>
            </div>
        {/if}
        {#if shown.note !== null}
            <p class="block-note">{shown.note}</p>
        {/if}
    </div>
{/snippet}

<dialog
    bind:this={dialog}
    class="series-list"
    aria-label={series.name}
    onclose={intents.series.close}
    onclick={(event) => {
        if (event.target === dialog) dialog.close();
    }}
>
    {#if panel?.kind === "block"}
        {@render block(panel)}
    {:else if panel?.kind === "sheet"}
        <Sheet sheet={panel} {intents} />
    {/if}
</dialog>
