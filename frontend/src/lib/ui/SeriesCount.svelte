<script lang="ts">
    import { gameRows } from "#lib/series.ts";
    import { back, closeList, openGame, openList, rereadWhileOpen, seriesList } from "#lib/table/seriesList.svelte.ts";
    import GameRowFace from "#lib/ui/GameRowFace.svelte";
    import GameSheet from "#lib/ui/GameSheet.svelte";
    import { words } from "#lib/words.ts";

    // The quiet mark on the felt; a tap opens the list of every game of the series, which reads again whenever the table
    // moves on while it is open. A table whose bar is gone shows no mark and opens the list from its menu through `open`.
    let {
        id,
        text,
        version,
        key = true,
        open = $bindable(false),
    }: { id: string; text: string; version: number; key?: boolean; open?: boolean } = $props();

    let sheet: HTMLDialogElement | undefined = $state();
    const rows = $derived(seriesList.entries === null ? null : gameRows(seriesList.entries));
    // The game opened from the list, which replaces the list in the panel until the way back is tapped.
    const opened = $derived(rows?.find((row) => row.number === seriesList.opened) ?? null);

    $effect(() => {
        if (open) openList();
        else closeList();
    });

    const table = $derived({ id, version });
    $effect(() => rereadWhileOpen(table));

    $effect(() => {
        if (seriesList.open && sheet !== undefined && !sheet.open) sheet.showModal();
    });
</script>

{#if key}
    <button
        type="button"
        class="series-count"
        class:unfolded={open}
        aria-expanded={open}
        aria-label={words["table.seriesList"]}
        onclick={() => {
            open = true;
        }}
    >
        <span>{text}</span>
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2.4"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <path d="M6 9l6 6 6-6" />
        </svg>
    </button>
{/if}
<dialog
    bind:this={sheet}
    class="game-list"
    aria-label={words["table.seriesList"]}
    onclose={() => {
        open = false;
    }}
    onclick={(event) => {
        if (event.target === sheet) sheet.close();
    }}
>
    {#if opened !== null}
        <GameSheet {id} row={opened} {back} />
    {:else}
        <div class="panel-body">
            <h3>{words["table.seriesListTitle"]}</h3>
            <ol class="rows">
                {#each rows ?? [] as row (row.number)}
                    <li>
                        <button
                            type="button"
                            class="grow"
                            onclick={() => {
                                openGame(row.number);
                            }}
                        >
                            <GameRowFace {row} />
                        </button>
                    </li>
                {/each}
            </ol>
            {#if seriesList.failed}
                <p class="empty" role="alert">{words["table.seriesListFailed"]}</p>
            {:else if rows?.length === 0}
                <p class="empty">{words["table.seriesListEmpty"]}</p>
            {/if}
        </div>
    {/if}
</dialog>
