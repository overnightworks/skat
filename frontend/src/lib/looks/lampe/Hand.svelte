<script lang="ts">
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import { cardDrag, type CardActions, type HandScene } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import { words } from "#lib/words.ts";

    // The viewer's own cards in a fan along the near edge. The look decides nothing: every card's state, its name and
    // the sentence about what to follow come from the scene. A playable card is one key; a card that may not go is
    // only a picture, so the keyboard reaches the cards that may be played and no other.
    const {
        hand,
        follow,
        busy,
        intents,
    }: {
        hand: HandScene;
        follow: string | null;
        busy: boolean;
        intents: Pick<SurfaceIntents, "lift" | "play">;
    } = $props();

    const dragged = cardDrag(() => hand.cards.map((entry) => entry.card));
    const actions: CardActions = {
        tap: (card) => {
            intents.lift(card);
        },
        play: (card) => intents.play(card),
    };
</script>

<ul class="holding" aria-label={hand.name} data-count={hand.cards.length}>
    {#each hand.cards as entry (`${entry.card.suit}-${entry.card.rank}`)}
        <li
            class="held"
            class:playable={entry.playable}
            class:lifted={entry.lifted}
            class:dragging={dragged.isRaised(entry.card)}
            data-trump={entry.trump}
        >
            {#if entry.playable}
                <button
                    type="button"
                    class="face-key"
                    aria-pressed={entry.lifted}
                    aria-label={entry.name}
                    disabled={busy}
                    onpointerdown={(event) => {
                        dragged.press(event, entry.card);
                    }}
                    onpointermove={dragged.move}
                    onpointerup={(event) => {
                        void dragged.release(event, actions);
                    }}
                    onpointercancel={dragged.cancel}
                    onclick={(event) => {
                        dragged.tapUnlessDragged(event, actions, entry.card);
                    }}
                >
                    <CardFace card={entry.card} />
                </button>
                {#if entry.lifted}
                    <span class="swipe" role="img" aria-label={words["play.swipeHint"]}>
                        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
                    </span>
                {/if}
            {:else}
                <span class="face-key" role="img" aria-label={entry.name}>
                    <CardFace card={entry.card} />
                </span>
            {/if}
        </li>
    {/each}
</ul>
{#if follow !== null}
    <p class="follow">{follow}</p>
{/if}
