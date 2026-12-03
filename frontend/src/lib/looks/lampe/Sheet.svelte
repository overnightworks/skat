<script lang="ts">
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import type { Card, SheetPanel, SheetSeat } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import { words } from "#lib/words.ts";
    import Eyes from "./Eyes.svelte";

    // One game of the list opened in the list's own panel: its row and the way back above, then the skat, the count and
    // every seat's cards, then its tricks, which are all that scrolls.
    const { sheet, intents }: { sheet: SheetPanel; intents: SurfaceIntents } = $props();
    const game = $derived(sheet.game);
</script>

{#snippet dot(seat: SheetSeat, label?: string)}
    <span class="dot" data-seat={seat.seat} role="img" aria-label={label ?? seat.name}>{seat.initial}</span>
{/snippet}

{#snippet skatTakers(takers: readonly SheetSeat[])}
    {#each takers as taker (taker.seat)}
        {@render dot(taker, words["table.sheetSkatTaker"]({ name: taker.name }))}
    {/each}
{/snippet}

{#snippet minis(cards: readonly Card[])}
    <span class="minis">
        {#each cards as card (`${card.suit}-${card.rank}`)}
            <span class="mini"><CardFace {card} /></span>
        {/each}
    </span>
{/snippet}

<div class="game-sheet" role="group" aria-label={sheet.name}>
    <div class="sheet-head">
        <button type="button" class="sheet-back" aria-label={words["table.sheetBack"]} onclick={intents.series.back}>
            <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                <path d="M14.5 5.5 8 12l6.5 6.5" />
            </svg>
        </button>
        <span class="sheet-game">
            <span class="nr">{game.number}</span>
            <span class="dot" data-seat={game.subjectSeat} aria-hidden="true">{game.initial}</span>
            <span class="txt">
                <b>{game.name}</b>
                {#if game.line !== null}<small>{game.line}</small>{/if}
            </span>
            <span class="val">{game.value}</span>
            <span class="gain" class:minus={game.lost}>{game.gain}</span>
        </span>
    </div>
    {#if sheet.note !== null}
        <p class="sheet-note">{sheet.note}</p>
    {:else if sheet.view !== null}
        {@const view = sheet.view}
        {@const cards = view.cards}
        {#if cards === null}
            <p class="sheet-note">{words["table.sheetNoCards"]}</p>
        {:else}
            <div class="skatline">
                <span class="pair">
                    <small>{words["table.sheetSkat"]}</small>
                    {@render minis(cards.skat)}
                    {#if cards.laidSkat.length === 0}{@render skatTakers(cards.skatTakers)}{/if}
                </span>
                {#if cards.putAway.length > 0}
                    <span class="puts">
                        {#each cards.putAway as put (put.by.seat)}
                            <span class="pair">
                                <small>{words["table.sheetPutAway"]}</small>
                                {#if view.count.kind === "ramsch"}{@render dot(
                                        put.by,
                                        words["table.sheetPutBy"]({ name: put.by.name }),
                                    )}{/if}
                                {@render minis(put.cards)}
                            </span>
                        {/each}
                    </span>
                {/if}
                {#if cards.laidSkat.length > 0}
                    <span class="pair">
                        <small>{words["table.sheetSkatLaid"]}</small>
                        {@render minis(cards.laidSkat)}
                        {@render skatTakers(cards.skatTakers)}
                    </span>
                {/if}
            </div>
        {/if}
        {#if view.count.kind === "declared"}
            {#if sheet.eyes}
                <Eyes sides={view.count.sides} points={view.count.points} />
            {/if}
        {:else}
            <div class="seat-eyes">
                {#each view.count.seats as each (each.seat.seat)}
                    <span class:most={each.most}>{@render dot(each.seat)}{each.points}</span>
                {/each}
            </div>
        {/if}
        {#if cards !== null}
            <div class="seat-hands">
                {#each cards.hands as hand (hand.seat.seat)}
                    <div class="seat-hand">
                        {@render dot(hand.seat)}
                        <span class="minis">
                            {#each hand.cards as each (`${each.card.suit}-${each.card.rank}`)}
                                <span
                                    class={["hc", each.state]}
                                    title={each.state === "played"
                                        ? undefined
                                        : each.state === "put-away"
                                          ? words["table.sheetCardPutAway"]
                                          : words["table.sheetCardUnplayed"]}
                                >
                                    <span class="mini"><CardFace card={each.card} /></span>
                                </span>
                            {/each}
                        </span>
                    </div>
                {/each}
            </div>
            <ol class="tricks" class:long={sheet.long}>
                {#each cards.tricks as trick (trick.number)}
                    <li
                        class={["trick-row", trick.side]}
                        aria-label={words["table.sheetTrick"]({ number: String(trick.number) })}
                    >
                        <span class="nr">{trick.number}</span>
                        <span class="minis">
                            {#each trick.cards as each (`${each.card.suit}-${each.card.rank}`)}
                                <span class="trick-card">
                                    <span class="mini"><CardFace card={each.card} /></span>
                                    <span class="by" role="img" aria-label={each.by.name}>{each.by.initial}</span>
                                </span>
                            {/each}
                        </span>
                        {#if trick.taker !== null}{@render dot(trick.taker)}{/if}
                        {#if trick.points !== null}<span class="pts">{trick.points}</span>{/if}
                    </li>
                {/each}
                {#if view.end !== null}
                    <li class="trick-row ended">
                        <span class="nr">⚑</span><b>{view.end.label}</b>
                        {#if view.end.by !== null}{@render dot(view.end.by)}{/if}
                    </li>
                {/if}
            </ol>
        {/if}
    {/if}
</div>
