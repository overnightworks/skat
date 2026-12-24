<script lang="ts">
    import { onMount, type Snippet } from "svelte";
    import { visitPush } from "#lib/webPush.svelte.ts";

    let { children }: { children: Snippet } = $props();

    // One visit per load of a signed-in page brings this device's push in line with the person's choice.
    onMount(() => {
        void visitPush();
    });
</script>

{@render children()}
