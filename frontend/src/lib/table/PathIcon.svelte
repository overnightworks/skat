<script lang="ts">
    // The table's line icon: one path in a 24-unit frame, drawn in the colour of its text.
    const { path, width = 2.6 }: { path: string; width?: number } = $props();
</script>

<svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width={width}
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
>
    <path d={path} />
</svg>
