<script lang="ts">
    import { isFramedInCallMode } from "#lib/callFrame.ts";
    import NewTableButton from "../../routes/(start)/NewTableButton.svelte";

    // The key that opens another table, which a look may not import from the routes; a call has its own way to one.
</script>

{#if !isFramedInCallMode()}
    <NewTableButton />
{/if}
