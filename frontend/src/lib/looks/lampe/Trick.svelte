<script lang="ts">
    import type { Attachment } from "svelte/attachments";
    import { marks } from "#lib/table/anchors.ts";
    import type { FeltCard, TrickScene } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";

    // The cards played to the trick, each at its player's side under that player's name, on the felt's middle. The game's
    // sign stands behind them and, when the trick that lies there is the viewer's, the word for it above them; both are
    // for the eye, since the chairs and the cards tell the same to a screen reader. Every card is drawn where it rests,
    // off its slot by its own lie, and marks that place and the pieces a moment moves: the card, the shade it casts on
    // the felt, its back and its player's name. The shade and the back are for the eye alone.
    const { trick }: { trick: TrickScene } = $props();

    const slotOf = (seat: number) => ({ role: "trick-slot", seat }) as const;

    // The sheet reads the lie from the element, set as properties since the page's style policy admits no style attribute.
    const lies =
        ({ x, y, turn }: FeltCard["lie"]): Attachment<HTMLElement> =>
        (lying) => {
            lying.style.setProperty("--lie-x", String(x));
            lying.style.setProperty("--lie-y", String(y));
            lying.style.setProperty("--lie-turn", `${String(turn)}deg`);
        };
</script>

<div class="trick-area">
    {#if trick.sign !== null}
        <span class="trick-sign" data-sign={trick.sign} aria-hidden="true">
            {#if trick.sign !== "grand" && trick.sign !== "null"}
                <svg viewBox="0 0 100 100" focusable="false"><use href={`#suit-${trick.sign}`} /></svg>
            {/if}
        </span>
    {/if}
    <ul class="trick" aria-label={trick.name}>
        {#each trick.cards as laid (`${laid.card.suit}-${laid.card.rank}`)}
            {@const slot = slotOf(laid.seat)}
            <li class="laid" data-slot={laid.slot} data-seat={laid.seat} data-takes={laid.takes}>
                <span class="lying" {@attach lies(laid.lie)} {@attach marks(slot)}>
                    <span class="shade" aria-hidden="true" {@attach marks(slot, "shade")}></span>
                    <span class="face" role="img" aria-label={laid.face} {@attach marks(slot, "card")}>
                        <CardFace card={laid.card} />
                        <span class="rear" {@attach marks(slot, "rear")}></span>
                    </span>
                </span>
                <span class="tag-name" {@attach marks(slot, "name")}>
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
