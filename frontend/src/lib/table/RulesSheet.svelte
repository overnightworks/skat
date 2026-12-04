<script lang="ts">
    import type { RuleRow } from "#lib/tableRules.ts";
    import RuleMark from "#lib/table/RuleMark.svelte";
    import { words } from "#lib/words.ts";

    // The table's rules as a modal sheet: the title, the lock badge with its info, one row per rule and the key that
    // closes it. `open` shows it; closing hands the focus back to the control that opened it, which `opener` names.
    let {
        rows,
        open = $bindable(false),
        opener,
    }: { rows: readonly RuleRow[]; open?: boolean; opener: () => HTMLElement | undefined } = $props();

    let sheet: HTMLDialogElement | undefined = $state();
    let lockInfoShown = $state(false);

    $effect(() => {
        if (open && sheet !== undefined && !sheet.open) {
            lockInfoShown = false;
            sheet.showModal();
        }
    });
</script>

<dialog
    bind:this={sheet}
    class="rules-sheet"
    aria-label={words["rules.title"]}
    onclose={() => {
        open = false;
        opener()?.focus();
    }}
>
    <h3>{words["rules.title"]}</h3>
    <span class="lockbadge">
        <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2.2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
        >
            <rect x="5" y="10.5" width="14" height="10" rx="2.5" />
            <path d="M8.5 10.5V7.5a3.5 3.5 0 0 1 7 0v3" />
        </svg>
        {words["rules.lockBadge"]}
        <button
            type="button"
            class="info"
            aria-label={words["rules.info"]}
            aria-expanded={lockInfoShown}
            aria-controls="rules-lock-info"
            onclick={() => {
                lockInfoShown = !lockInfoShown;
            }}
        >
            {words["rules.infoMark"]}
        </button>
    </span>
    {#if lockInfoShown}
        <p id="rules-lock-info" class="lockinfo">{words["rules.lockInfo"]}</p>
    {/if}
    <div class="rrows">
        {#each rows as row (row.id)}
            <div class="rrow">
                <span class="ic"><RuleMark id={row.id} /></span>
                <span class="txt">
                    <b>{row.name}</b>
                    <small>
                        {#each row.settings as setting (setting)}
                            <span>{setting}</span>
                        {/each}
                    </small>
                </span>
            </div>
        {/each}
    </div>
    <div class="btns">
        <button
            type="button"
            class="button-glass"
            onclick={() => {
                sheet?.close();
            }}
        >
            {words["rules.close"]}
        </button>
    </div>
</dialog>
