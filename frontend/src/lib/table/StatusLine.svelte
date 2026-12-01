<script lang="ts">
    import "./status.css";

    // The second live region of a table that a look draws: a lasting state of the line, said when its sentence
    // arrives and drawn here for the eye, so a look draws no copy of it. It stays mounted and only its text changes.
    const { text }: { text: string | null } = $props();
</script>

<p class="table-status" class:standing={text !== null} role="status">
    {#if text !== null}<span class="table-status-spin"></span>{text}{/if}
</p>
