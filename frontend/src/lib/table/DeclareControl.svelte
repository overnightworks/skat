<script lang="ts">
    import { words } from "#lib/words.ts";
    import { isSuitGame, SKAT_SIZE } from "../../routes/(start)/tables.ts";
    import type { DeclareScene } from "./declaring.ts";
    import type { DeclareIntents } from "./intents.ts";

    // The declarer's tray, which every look composes: the choice between the skat and Hand, the two cards put back,
    // and the row of games with the levels of the chosen one. It holds no live region, since a refused step is said
    // where the table says its notes. The class names are the look's hooks; the key the table waits on carries
    // `turnkey` and the sheen, as the bid control's step key does.
    const { part, declaring }: { part: DeclareScene; declaring: DeclareIntents } = $props();

    const CHECK = "M5 12.5l4.5 4.5L19 7.5";
    const UP = "M12 19V5M6 11l6-6 6 6";
    const DOWN = "M12 5v14M6 13l6 6 6-6";
    // A sign stands above the name of a game that is no suit.
    const SIGNS = { grand: "G", null: "0" };
</script>

{#snippet icon(path: string)}
    <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2.6"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
    >
        <path d={path} />
    </svg>
{/snippet}

{#snippet word(text: string)}{text}{/snippet}

{#snippet stageKey(path: string, label: string, on: boolean, tap: () => void)}
    <button type="button" class="button button-stage" class:turnkey={on} disabled={!on} onclick={tap}>
        {#if on}
            <span class="sheen" aria-hidden="true"></span>
        {/if}
        {@render icon(path)}{@render word(label)}
    </button>
{/snippet}

<div class={["declare", part.stage]}>
    {#if part.stage === "choosing"}
        <p class="declare-head">
            <b>{part.head.youPlay}</b>
            <span>{part.head.againstYou}</span>
        </p>
        <div class="declare-keys">
            <button type="button" class="button" disabled={part.busy} onclick={declaring.playHand}>
                {@render word(words["declare.playHand"])}
            </button>
            {@render stageKey(UP, words["declare.takeTheSkat"], !part.busy, declaring.take)}
        </div>
    {:else if part.stage === "discarding"}
        <p class="declare-head">
            <b>{words["declare.pickTwo"]}</b>
            <span class="dots" aria-hidden="true">
                {#each { length: SKAT_SIZE }, place (place)}
                    <i class:on={place < part.picked}></i>
                {/each}
            </span>
        </p>
        <div class="declare-keys">
            {@render stageKey(DOWN, words["declare.putBack"], part.mayPutBack, declaring.putBack)}
        </div>
    {:else}
        <div class="games">
            {#each part.games as key (key.game)}
                <button
                    type="button"
                    class={["game", key.game]}
                    aria-pressed={key.pressed}
                    disabled={part.busy}
                    onclick={() => {
                        declaring.choose(key.game);
                    }}
                >
                    <span class="sign" aria-hidden="true">
                        {#if isSuitGame(key.game)}
                            <svg viewBox="0 0 100 100"><use href={`#suit-${key.game}`} /></svg>
                        {:else}
                            {SIGNS[key.game]}
                        {/if}
                    </span>
                    <span class="name">{key.name}</span>
                </button>
            {/each}
        </div>
        <div class="levels">
            {#each part.levels as key (key.level)}
                <button
                    type="button"
                    class="level"
                    aria-pressed={key.ticked}
                    disabled={key.fixed || part.busy}
                    onclick={() => {
                        declaring.tick(key.level);
                    }}
                >
                    {#if key.ticked}
                        {@render icon(CHECK)}
                    {/if}
                    {@render word(key.name)}
                </button>
            {/each}
            {#if part.noLevels !== null}
                <span class="no-levels">{part.noLevels}</span>
            {/if}
        </div>
        <div class="declare-keys">
            {#if part.tapAGame !== null}
                <span class="tap-a-game">{part.tapAGame}</span>
            {/if}
            {@render stageKey(CHECK, words["declare.announceGame"], part.mayDeclare, declaring.declare)}
        </div>
    {/if}
</div>
