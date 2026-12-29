<script lang="ts">
    import type { RamschMarks } from "#lib/ramschView.ts";
    import { words } from "#lib/words.ts";
    import AgentSparkle from "./AgentSparkle.svelte";

    const { marks, initial }: { marks: RamschMarks; initial: string } = $props();
</script>

{#if marks.thinks}
    <span class="mark think">
        <AgentSparkle />
        {`${words["table.thinks"]}`}
    </span>
{/if}
{#if marks.pushed}
    <span class="bubble word">
        <span class="dot" aria-hidden="true">{initial}</span>
        {`${words["table.push"]}`}
    </span>
{/if}
