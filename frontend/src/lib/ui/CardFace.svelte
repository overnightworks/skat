<script lang="ts">
    import type { Card, Rank, Suit } from "../../routes/(start)/tables.ts";
    import { words } from "#lib/words.ts";

    const SUIT_FILL: Record<Suit, string> = { kreuz: "#17191c", pik: "#14873f", herz: "#d81f35", karo: "#ec9800" };
    // The letter of a Karo card is darker than its symbol, so it stays readable on the cream face.
    const SUIT_INK: Record<Suit, string> = { kreuz: "#17191c", pik: "#14873f", herz: "#d81f35", karo: "#d58300" };

    const RANK_LETTERS: Record<Rank, string> = {
        seven: "7",
        eight: "8",
        nine: "9",
        ten: "10",
        jack: words["card.letterJack"],
        queen: words["card.letterQueen"],
        king: words["card.letterKing"],
        ace: words["card.letterAce"],
    };

    const CARD_MIDDLE = 70;

    const { card }: { card: Card } = $props();

    const symbol = $derived(`#suit-${card.suit}`);
    const fill = $derived(SUIT_FILL[card.suit]);
    const ink = $derived(SUIT_INK[card.suit]);
    const letter = $derived(RANK_LETTERS[card.rank]);
</script>

{#snippet corner()}
    <text class="index" class:ten={card.rank === "ten"} x="12" y="24" text-anchor="middle" fill={ink}>{letter}</text>
    <use href={symbol} x="5" y="28" width="14" height="14" {fill} />
{/snippet}

<svg class="card-face" viewBox="0 0 100 140" aria-hidden="true" data-suit={card.suit} data-rank={card.rank}>
    <rect
        x=".75"
        y=".75"
        width="98.5"
        height="138.5"
        rx="7"
        fill="url(#card-fill)"
        stroke="#cfc6b1"
        stroke-width="1.5"
    />
    {@render corner()}
    <g transform="rotate(180 50 70)">{@render corner()}</g>
    {#if card.rank === "ace"}
        <circle cx="50" cy={CARD_MIDDLE} r="31" fill="none" stroke={fill} stroke-opacity=".22" stroke-width="1.4" />
        <use href={symbol} x="27" y="47" width="46" height="46" {fill} />
    {:else if card.rank === "jack" || card.rank === "queen" || card.rank === "king"}
        <use href="#court-frame-{card.rank}" />
        <text class="court" x="50" y="91" text-anchor="middle" fill={ink}>{letter}</text>
        <use href={symbol} x="40.5" y="97" width="19" height="19" {fill} />
    {:else}
        <use href="#pips-{card.suit}-{card.rank}" {fill} />
    {/if}
</svg>
