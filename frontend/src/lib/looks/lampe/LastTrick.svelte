<script lang="ts">
    import { closeOnEscape } from "#lib/closeOnEscape.ts";
    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import { closeOnAnyTap } from "#lib/table/closeOnAnyTap.ts";
    import type { LastTrickScene } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import type { Attachment } from "svelte/attachments";

    // The key that shows the last trick again, and the sheet it opens over the felt: the cards in the order they were
    // played, each under its player's name, headed by who took them. The key stands from the first deal on and can be
    // pressed once a trick lies in a pile. The sheet goes back to its pile on any tap, which plays nothing, on Escape,
    // when the next card is played, and by itself after a moment.
    const {
        lastTrick,
        intents,
    }: { lastTrick: LastTrickScene; intents: Pick<SurfaceIntents, "showLastTrick" | "hideLastTrick"> } = $props();

    // How long the sheet stands unless the person puts it back sooner: long enough to read three cards.
    const LAST_TRICK_STANDS_MILLISECONDS = 2600;

    // The timer is no movement: it runs with motion off too.
    function closeAfter(milliseconds: number, close: () => void): Attachment {
        return () => {
            const timer = setTimeout(close, milliseconds);
            return () => {
                clearTimeout(timer);
            };
        };
    }
</script>

{#snippet face()}
    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
        <rect
            x="7"
            y="4"
            width="10"
            height="14"
            rx="1.8"
            fill="none"
            stroke="currentColor"
            stroke-width="1.7"
            transform="rotate(-12 12 11)"
        />
        <rect
            x="8"
            y="6"
            width="10"
            height="14"
            rx="1.8"
            fill="currentColor"
            opacity=".9"
            transform="rotate(8 13 13)"
        />
    </svg>
    <span aria-hidden="true">{lastTrick.key}</span>
{/snippet}
{#if lastTrick.trick === null}
    <button type="button" class="last-key" aria-label={lastTrick.name} disabled>{@render face()}</button>
{:else}
    {@const takerSeat = lastTrick.trick.takerSeat}
    <button
        type="button"
        class="last-key"
        aria-label={lastTrick.name}
        onclick={() => {
            intents.showLastTrick(takerSeat);
        }}
    >
        {@render face()}
    </button>
{/if}
{#if lastTrick.trick !== null && lastTrick.shown}
    {@const trick = lastTrick.trick}
    <div
        class="last-trick"
        role="dialog"
        aria-label={lastTrick.name}
        {@attach closeOnAnyTap(intents.hideLastTrick)}
        {@attach closeOnEscape(intents.hideLastTrick)}
        {@attach closeAfter(LAST_TRICK_STANDS_MILLISECONDS, intents.hideLastTrick)}
    >
        <b>{`${lastTrick.name} · ${trick.taker}`}</b>
        <ul>
            {#each trick.cards as laid (laid.seat)}
                <li>
                    <span class="who-laid">{laid.name}</span>
                    <span class="face" role="img" aria-label={laid.face}><CardFace card={laid.card} /></span>
                </li>
            {/each}
        </ul>
    </div>
{/if}
