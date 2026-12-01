<script lang="ts">
    import { inDisplayOrder } from "#lib/handOrder.ts";
    import { cardLook, type PlayingHand } from "#lib/playView.ts";
    import { mayPick } from "#lib/pushView.ts";
    import { cardDrag } from "#lib/table/cardDrag.svelte.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import { words } from "#lib/words.ts";
    import { cardName, includesCard, type Card, type Game, type Picking } from "../../routes/(start)/tables.ts";

    const {
        cards,
        game,
        picking,
        playing,
    }: {
        cards: readonly Card[];
        game: Game | null;
        picking?: Picking | undefined;
        playing?: PlayingHand | undefined;
    } = $props();

    const ordered = $derived(inDisplayOrder(cards, game));

    const dragged = cardDrag(() => cards);
    const raised = $derived(dragged.raised);
</script>

<div class="own-hand" class:picking={picking !== undefined}>
    {#each ordered as card (`${card.suit}-${card.rank}`)}
        {@const look = cardLook(playing, card)}
        {@const pickable = picking === undefined || mayPick(picking, card)}
        <div
            class="card"
            class:ok={look === "legal"}
            class:touch={look === "lifted"}
            class:no={look === "dimmed" || !pickable}
            class:dragging={raised !== null && includesCard([raised], card)}
        >
            {#if picking !== undefined}
                <button
                    type="button"
                    class="pick"
                    class:picked={includesCard(picking.picked, card)}
                    aria-pressed={includesCard(picking.picked, card)}
                    aria-label={cardName(card)}
                    disabled={picking.disabled || !pickable}
                    onclick={() => {
                        picking.toggle(card);
                    }}
                >
                    <CardFace {card} />
                </button>
            {:else if playing !== undefined && (look === "legal" || look === "lifted")}
                <button
                    type="button"
                    class="play"
                    aria-pressed={look === "lifted"}
                    aria-label={cardName(card)}
                    disabled={playing.disabled}
                    onpointerdown={(event) => {
                        dragged.press(event, card);
                    }}
                    onpointermove={dragged.move}
                    onpointerup={(event) => {
                        void dragged.release(event, playing);
                    }}
                    onpointercancel={dragged.cancel}
                    onclick={(event) => {
                        dragged.tapUnlessDragged(event, playing, card);
                    }}
                >
                    <CardFace {card} />
                </button>
                {#if look === "lifted"}
                    <span class="swipe" role="img" aria-label={words["play.swipeHint"]}>
                        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
                    </span>
                {/if}
            {:else}
                <CardFace {card} />
            {/if}
        </div>
    {/each}
</div>
