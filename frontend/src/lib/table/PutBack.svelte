<script lang="ts">
    import { words } from "#lib/words.ts";
    import { SKAT_SIZE } from "../../routes/(start)/tables.ts";
    import PathIcon from "./PathIcon.svelte";
    import StepKey from "./StepKey.svelte";

    // The two cards put back as the skat, which both trays draw: the head with a dot for each card picked, and the key
    // the table waits on once two are.
    const { picked, mayPutBack, onputback }: { picked: number; mayPutBack: boolean; onputback: () => void } = $props();

    const DOWN = "M12 5v14M6 13l6 6 6-6";
</script>

<p class="declare-head">
    <b>{words["declare.pickTwo"]}</b>
    <span class="dots" aria-hidden="true">
        {#each { length: SKAT_SIZE }, place (place)}
            <i class:on={place < picked}></i>
        {/each}
    </span>
</p>
<div class="declare-keys">
    <StepKey on={mayPutBack} onclick={onputback}><PathIcon path={DOWN} />{words["declare.putBack"]}</StepKey>
</div>
