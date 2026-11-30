<script lang="ts">
    import type { ComponentProps } from "svelte";
    import TwoTapKey from "#lib/table/TwoTapKey.svelte";

    // Today's surface's name for the two-tap key, which stands in `lib/table/` for every look.
    const props: ComponentProps<typeof TwoTapKey> = $props();
</script>

<TwoTapKey {...props} />
