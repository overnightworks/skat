<script lang="ts">
    import type { TrickScene } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";

    // The cards played to the trick, each at its player's side under that player's name, on the felt's middle. The game's
    // sign stands behind them and, when the trick that lies there is the viewer's, the word for it above them; both are
    // for the eye, since the chairs and the cards tell the same to a screen reader.
    const { trick }: { trick: TrickScene } = $props();
</script>

<div class="trick-area">
    {#if trick.sign !== null}
        <span class="trick-sign" data-sign={trick.sign} aria-hidden="true">
            {#if trick.sign === "grand"}
                G
            {:else if trick.sign === "null"}
                0
            {:else}
                <svg viewBox="0 0 100 100" focusable="false"><use href={`#suit-${trick.sign}`} /></svg>
            {/if}
        </span>
    {/if}
    <ul class="trick" aria-label={trick.name}>
        {#each trick.cards as laid (`${laid.card.suit}-${laid.card.rank}`)}
            <li class="laid" data-slot={laid.slot} data-seat={laid.seat}>
                <span class="lying" role="img" aria-label={laid.face}><CardFace card={laid.card} /></span>
                <span class="tag-name">
                    <span class="dot" aria-hidden="true">{laid.initial}</span>
                    <span class="who-laid">{laid.name}</span>
                </span>
            </li>
        {/each}
    </ul>
    {#if trick.forYou !== null}
        <p class="for-you" aria-hidden="true">{trick.forYou}</p>
    {/if}
</div>
