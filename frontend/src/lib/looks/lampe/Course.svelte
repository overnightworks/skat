<script lang="ts">
    import type { Card, GameCourse, SheetSeat } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import { words } from "#lib/words.ts";
    import Eyes from "./Eyes.svelte";

    // One game's course as its sheet reads: the skat, the count and every seat's cards, then its tricks and the end line.
    // The list's sheet and the result both draw it, and it holds no sentence of its own beyond the sheet's words.
    const { course }: { course: GameCourse } = $props();
</script>

{#snippet dot(seat: SheetSeat, label?: string)}
    <span
        class="dot"
        class:typed-name={label === undefined && seat.typed}
        data-seat={seat.seat}
        role="img"
        aria-label={label ?? seat.name}
    >
        <span class:typed-name={seat.typed}>{seat.initial}</span>
    </span>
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

<div class="course">
    {#if course.note !== null}
        <p class="sheet-note">{course.note}</p>
    {:else if course.view !== null}
        {@const view = course.view}
        {@const cards = view.cards}
        {#if cards === null}
            <p class="sheet-note">{words["table.sheetNoCards"]}</p>
        {:else}
            <div class="skatline">
                <span class="pair">
                    <small>{words["table.sheetSkat"]}</small>
                    {@render minis(cards.skat)}
                    <span class="skat-eyes">{words["result.eyes"]({ points: cards.skatPoints })}</span>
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
            {#if course.eyes}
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
            <ol class="tricks" class:long={course.long}>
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
                                    <span
                                        class="by"
                                        class:typed-name={each.by.typed}
                                        role="img"
                                        aria-label={each.by.name}
                                    >
                                        {each.by.initial}
                                    </span>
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
