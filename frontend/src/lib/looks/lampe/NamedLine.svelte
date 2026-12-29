<script lang="ts">
    import type { NamedSentence } from "#lib/table/scene.ts";

    // A sentence about one player with the name in an element of its own, which alone gives way where a box is short.
    const { sentence }: { sentence: NamedSentence } = $props();
</script>

{sentence.before}<span class="typed-name">{sentence.name}</span>{sentence.after}
