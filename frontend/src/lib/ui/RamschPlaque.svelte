<script lang="ts">
    import type { RamschPlaque } from "#lib/ramschView.ts";
    import { sentenceText } from "#lib/table/namedSentence.ts";
    import { words } from "#lib/words.ts";

    const { plaque }: { plaque: RamschPlaque } = $props();
</script>

<div class="plaque ramsch">
    <span class="game">{`${words["table.ramsch"]}`}</span>
    {#if plaque.pushes !== null}
        <span class="game pushes">
            {`${plaque.pushes}`}
            {#if plaque.factor !== null}
                <b>{plaque.factor}</b>
            {/if}
        </span>
    {/if}
    {#if plaque.acting !== null}
        <span class="game">
            {`${sentenceText(plaque.acting)}`}
            <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
        </span>
    {/if}
    {#if plaque.waiting}
        <span class="game">
            {`${words["table.waitingForPlayers"]}`}
            <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
        </span>
    {/if}
</div>
