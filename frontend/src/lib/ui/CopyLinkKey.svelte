<script lang="ts">
    import { words } from "#lib/words.ts";

    const { oncopy }: { oncopy: () => void } = $props();
</script>

<button type="button" class="row link" onclick={oncopy}>
    <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        aria-hidden="true"
    >
        <path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.2 1.2" />
        <path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2" />
    </svg>
    <span class="label">{`${words["table.copyLink"]}`}</span>
</button>
