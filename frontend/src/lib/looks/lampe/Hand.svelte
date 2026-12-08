<script lang="ts">
    import { marks } from "#lib/table/anchors.ts";
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import { cardDrag, type CardActions, type HandScene } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import { words } from "#lib/words.ts";

    // The viewer's own cards in a fan along the near edge. The look decides nothing: every card's state, its name and
    // the sentence about what to follow come from the scene. A playable card is one key; a card that may not go is
    // only a picture, so the keyboard reaches the cards that may be played and no other. The play row above the hand
    // holds that sentence and, while the table offers the viewer a Kontra or Re word, its live key; while the first card
    // waits on her, „Kein …“ stands beside it. A key never stands greyed: it shows only while the word can be said, and a
    // word under way keeps its colour. Each card marks the pieces a moment moves, both drawn where the fan rests the
    // card: the one that slides along the fan, which is where the card stands, and in it the one that is carried into
    // the hand, with the card's back over its face for the part of the way it is carried face down. Off
    // turn, while a hand is in play, every card is a toggle key that chooses it ahead (a tap on another moves the
    // choice, a second tap takes it back): the chosen card stands raised with its tag, and the play row says it falls
    // once the viewer is on turn. A card the viewer took from the skat carries the skat's tag for as long as the scene
    // marks it; its name says the same, so the tag is a picture only.
    const {
        hand,
        follow,
        busy,
        intents,
    }: {
        hand: HandScene;
        follow: string | null;
        busy: boolean;
        intents: Pick<SurfaceIntents, "lift" | "play" | "ahead" | "kontra" | "declaring">;
    } = $props();

    const dragged = cardDrag(() => hand.cards.map((entry) => entry.card));
    // The viewer is on turn or off turn, never both, so one line serves: what to follow, or that the chosen card falls.
    const line = $derived(follow ?? hand.aheadLine);
    const actions: CardActions = {
        tap: (card) => {
            intents.lift(card);
        },
        play: (card) => intents.play(card),
    };
</script>

<ul class="holding" aria-label={hand.name} data-count={hand.cards.length} data-held={hand.held}>
    {#each hand.cards as entry (`${entry.card.suit}-${entry.card.rank}`)}
        {@const held = { role: "held", card: entry.card } as const}
        <li
            class="held"
            class:playable={entry.playable}
            class:lifted={entry.lifted}
            class:markable={hand.marking}
            class:ahead={entry.ahead}
            class:pickable={entry.picked !== null && entry.mayPick}
            class:picked={entry.picked === true}
            class:dragging={dragged.isRaised(entry.card)}
            data-trump={entry.trump}
        >
            <span class="slides" {@attach marks(held)}>
                <span class="flies" {@attach marks(held, "card")}>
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
                    {:else if hand.marking}
                        <button
                            type="button"
                            class="face-key"
                            aria-pressed={entry.ahead}
                            aria-label={entry.name}
                            onclick={() => {
                                intents.ahead(entry.card);
                            }}
                        >
                            <CardFace card={entry.card} />
                        </button>
                        {#if entry.ahead}
                            <span class="ahead-tag">{words["play.aheadTag"]}</span>
                        {/if}
                    {:else if hand.picking !== null}
                        <button
                            type="button"
                            class="face-key"
                            aria-pressed={entry.picked === true}
                            aria-label={entry.name}
                            disabled={hand.picking.disabled || !entry.mayPick}
                            onclick={() => {
                                intents.declaring.pick(entry.card);
                            }}
                        >
                            <CardFace card={entry.card} />
                        </button>
                    {:else}
                        <span class="face-key" role="img" aria-label={entry.name}>
                            <CardFace card={entry.card} />
                        </span>
                    {/if}
                    {#if entry.fromSkat}
                        <span class="skat-tag" aria-hidden="true">{words["table.sheetSkat"]}</span>
                    {/if}
                    <span class="rear" aria-hidden="true" {@attach marks(held, "rear")}></span>
                </span>
            </span>
        </li>
    {/each}
</ul>
{#if line !== null || hand.kontra !== null}
    <div class="play-row">
        {#if hand.kontra !== null}
            {@const kontra = hand.kontra}
            <div class="word-keys">
                {#if kontra.decline !== null}
                    <button type="button" class="decline-key" disabled={kontra.busy} onclick={intents.kontra.decline}>
                        {kontra.decline}
                    </button>
                {/if}
                <button
                    type="button"
                    class="word-key"
                    data-word={kontra.kind}
                    disabled={kontra.busy}
                    onclick={intents.kontra.say}
                >
                    {kontra.word}
                </button>
            </div>
        {/if}
        {#if line !== null}
            <p class="follow">{line}</p>
        {/if}
    </div>
{/if}
