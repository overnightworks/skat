<script lang="ts">
    import type { BlockPanel } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";

    // A series as a Skatblock on squared paper: the games in the order played, each running total in its player's
    // column, the leader circled. A tap on a game opens it; the list's block closes, the ended table's lies on its page.
    const {
        panel,
        onopengame,
        onclose,
    }: { panel: BlockPanel; onopengame: (number: number) => void; onclose?: () => void } = $props();
</script>

<div class="block">
    <header class="block-head">
        <b>{words["table.landmark"]}</b>
        {#if panel.title !== null}<span>{panel.title}</span>{/if}
        {#if onclose !== undefined}
            <button type="button" class="block-close" aria-label={words["rules.close"]} onclick={onclose}>
                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                    <path d="M6 6l12 12M18 6L6 18" />
                </svg>
            </button>
        {/if}
    </header>
    {#if panel.block !== null && panel.block.rows.length > 0}
        {@const sums = panel.block}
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
                                        onopengame(row.game.number);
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
    {#if panel.note !== null}
        <p class="block-note">{panel.note}</p>
    {/if}
</div>
