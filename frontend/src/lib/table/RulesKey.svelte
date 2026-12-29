<script lang="ts">
    import RulesSheet from "#lib/table/RulesSheet.svelte";
    import type { TableRules } from "#lib/tableRules.ts";
    import { words } from "#lib/words.ts";

    // The table's rules as one key that reads their words and opens their sheet.
    const { rules }: { rules: TableRules } = $props();

    let open = $state(false);
    let key: HTMLButtonElement | undefined = $state();
</script>

<button
    bind:this={key}
    type="button"
    class="rules-key"
    aria-haspopup="dialog"
    aria-label={words["rules.button"]}
    onclick={() => {
        open = true;
    }}
>
    {#each rules.chips as chip (chip.id)}
        <span class="rule">
            {chip.word}
            {#if chip.count !== null}
                <b role="img" aria-label={chip.count.label}>{chip.count.number}</b>
            {/if}
        </span>
    {/each}
</button>
<RulesSheet rows={rules.rows} bind:open opener={() => key} />
