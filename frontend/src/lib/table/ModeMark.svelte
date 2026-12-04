<script lang="ts">
    import LockIcon from "#lib/ui/LockIcon.svelte";
    import type { PlanMode } from "../../routes/(start)/tables.ts";
    import { QUESTION } from "./icons.ts";
    import PathIcon from "./PathIcon.svelte";

    // The mark of what a limit does above itself: a question to ask, a lock to hold fast.
    const { mode }: { mode: PlanMode } = $props();
</script>

{#if mode === "ask"}
    <PathIcon path={QUESTION} width={2.2} />
{:else}
    <LockIcon />
{/if}
