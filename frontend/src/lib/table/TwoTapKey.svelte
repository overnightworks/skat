<script lang="ts">
    import type { Snippet } from "svelte";
    import type { ClassValue } from "svelte/elements";
    import { TwoTap } from "./twoTap.svelte.ts";

    const {
        class: className,
        idle,
        armedWord,
        icon,
        onconfirm,
        arms = true,
        disarmOnOtherTap = true,
        disabled = false,
    }: {
        class: ClassValue;
        idle: string;
        armedWord: string;
        icon?: Snippet;
        onconfirm: () => void;
        // A key that does not arm confirms on its first tap.
        arms?: boolean;
        // A press anywhere else puts the armed key back; without it the time alone does.
        disarmOnOtherTap?: boolean;
        disabled?: boolean;
    } = $props();

    const rule = new TwoTap(
        () => {
            onconfirm();
        },
        () => arms,
    );
    let key: HTMLButtonElement | undefined;

    const word = $derived(rule.armed ? armedWord : idle);

    $effect(() => () => {
        rule.disarm();
    });
</script>

<svelte:window
    onpointerdown={(event: PointerEvent) => {
        if (disarmOnOtherTap && !key?.contains(event.target as Node)) rule.disarm();
    }}
/>

<button
    bind:this={key}
    type="button"
    class={["armed-key", className, rule.armed && "arm"]}
    {disabled}
    title={word}
    onclick={() => {
        rule.tap();
    }}
>
    {@render icon?.()}
    <span class="label">{word}</span>
    {#if rule.armed}
        <i class="run-out" aria-hidden="true"></i>
    {/if}
</button>
