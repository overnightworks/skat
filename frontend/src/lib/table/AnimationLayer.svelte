<script lang="ts">
    import type { Attachment } from "svelte/attachments";
    import { boxAt, marks } from "./anchors.ts";
    import type { AnimationSpec } from "./animation.ts";
    import type { Emote, ReactionsScene } from "./scene.ts";
    import { shapesDrawn } from "./shapes.ts";

    // The thrown things of the table: one drawing for each throw that lies, built from its spec's shapes and laid where
    // it lands, which the scene gives in shares of the felt's box as the page shows it. The layer stands upright over
    // the felt and under everything a person reads or taps; it takes no tap and is hidden from a screen reader, which
    // hears the throw from the announcement. It draws and marks; the reactions' moment plays on what it marks.
    const { reactions, specs }: { reactions: ReactionsScene; specs: Readonly<Record<Emote, AnimationSpec>> } = $props();

    let layer: HTMLElement | undefined = $state();

    // The felt's box off this layer's own, measured as the throws change: a throw lies for a moment only.
    const felt = $derived.by(() => {
        if (layer === undefined || reactions.thrown.length === 0) return null;
        const own = layer.getBoundingClientRect();
        const box = boxAt({ role: "felt" }) ?? own;
        return { left: box.left - own.left, top: box.top - own.top, width: box.width, height: box.height };
    });

    // A drawing is laid by numbers alone, which the look's sheet reads: pixels across and down the layer, and degrees.
    const laidAt =
        (x: number, y: number, turn: number): Attachment<HTMLElement> =>
        (drawing) => {
            drawing.style.setProperty("--x", String(x));
            drawing.style.setProperty("--y", String(y));
            drawing.style.setProperty("--turn", String(turn));
        };
</script>

<div class="thrown-layer" aria-hidden="true" bind:this={layer}>
    {#if felt !== null}
        {#each reactions.thrown as thrown (thrown.number)}
            <span
                class="thrown"
                data-reaction={thrown.emote}
                {@attach laidAt(felt.left + thrown.x * felt.width, felt.top + thrown.y * felt.height, thrown.turn)}
                {@attach marks({ role: "thrown", number: thrown.number })}
            >
                <svg focusable="false" {@attach shapesDrawn(specs[thrown.emote].shapes, { word: thrown.word })}></svg>
            </span>
        {/each}
    {/if}
</div>
