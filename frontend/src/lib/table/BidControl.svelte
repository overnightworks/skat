<script lang="ts">
    import type { Snippet } from "svelte";
    import { chipTap, limitAt, livePick, passAheadTap, stepWith, type BidLimit } from "#lib/bidBar.ts";
    import LockIcon from "#lib/ui/LockIcon.svelte";
    import { words } from "#lib/words.ts";
    import type { Game, PlanMode } from "../../routes/(start)/tables.ts";
    import type { BidPart } from "./auction.ts";
    import { BidChoice, HOLD_MILLISECONDS } from "./bidChoice.svelte.ts";
    import type { AuctionIntents } from "./intents.ts";

    // The viewer's bid control, which every look composes: the step key, the limit key for a picked value, „Weg“, the
    // chips, the key that opens the scale, the scale and the limit line. It holds no live region, since the word of a
    // plan taken back is said where the table says its words. The class names are the look's hooks: blue is what he
    // says now and brass what the table does for him.
    const { part, auction }: { part: BidPart; auction: AuctionIntents } = $props();

    const CHECK = "M5 12.5l4.5 4.5L19 7.5";
    const UP = "M12 19V5M6 11l6-6 6 6";
    const CROSS = "M6 6l12 12M18 6L6 18";
    const QUESTION = "M9.2 9.2a2.9 2.9 0 1 1 4 2.7c-.7.3-1.2.9-1.2 1.6v.8M12 18h.01";
    const DOTS = "M5.5 12h.01M12 12h.01M18.5 12h.01";

    const bid = new BidChoice(
        () => part,
        () => auction,
    );
    // Svelte wraps a handler written as a member in a function of its own; the bound arrow goes in as it stands.
    const { release } = bid;

    // The ring fills in the time the hold takes.
    function fillsWhileHeld(ring: HTMLElement): void {
        ring.style.setProperty("--hold-time", `${String(HOLD_MILLISECONDS)}ms`);
    }

    // The keyboard's value moves to the middle, clear of the fades; a pointer's press stays under the finger.
    function centresForTheKeyboard({ currentTarget }: FocusEvent & { currentTarget: HTMLElement }): void {
        if (currentTarget.matches(":focus-visible"))
            currentTarget.scrollIntoView({ block: "nearest", inline: "center" });
    }

    // The scale opens where the auction stands, with the values just bid still in sight.
    function openAtStanding(view: HTMLElement): void {
        const first = view.querySelector(".v:not(.gone)") as HTMLElement;
        view.scrollLeft = first.offsetLeft - 2 * first.offsetWidth;
    }
</script>

{#snippet icon(path: string, width: number)}
    <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width={width}
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
    >
        <path d={path} />
    </svg>
{/snippet}

{#snippet word(text: string | number)}{text}{/snippet}

{#snippet suit(game: Game | null)}
    {#if game !== null}
        <span class={["suit", game]} aria-hidden="true">
            <svg viewBox="0 0 100 100"><use href={`#suit-${game}`} /></svg>
        </span>
    {/if}
{/snippet}

{#snippet upTo(limit: BidLimit)}
    <span class="bis">{@render word(words["bid.upTo"])}{@render suit(limit.game)}<b>{limit.value}</b></span>
{/snippet}

{#snippet question()}{@render icon(QUESTION, 2.2)}{/snippet}

{#snippet lock()}<LockIcon />{/snippet}

<!-- Without a bar the table has said „Weg“ for him, and the keys only show what he chose. -->
{#snippet modeKey(limit: BidLimit, mode: PlanMode, label: string, mark: Snippet)}
    <button
        type="button"
        class:on={limit.mode === mode}
        aria-pressed={limit.mode === mode}
        disabled={part.bar === null}
        onclick={() => {
            void bid.plan({ kind: "limit", value: limit.value, mode });
        }}
    >
        {@render mark()}{@render word(label)}
    </button>
{/snippet}

{#snippet modes(limit: BidLimit)}
    <span class="mode" role="group" aria-label={words["bid.aboveLimit"]}>
        {@render modeKey(limit, "ask", words["bid.ask"], question)}
        {@render modeKey(limit, "fixed", words["bid.fixed"], lock)}
    </span>
{/snippet}

{#if part.bar !== null}
    {@const bar = part.bar}
    {@const pick = livePick(bar, bid.picked)}
    {@const step = stepWith(bar, pick)}
    <div class="bid">
        <div class="bid-keys">
            {#if step !== null}
                <button
                    type="button"
                    class="button button-stage"
                    class:turnkey={!bid.disabled}
                    disabled={bid.disabled}
                    onclick={() => {
                        void bid.say(step.action, step.value);
                    }}
                >
                    {#if !bid.disabled}
                        <span class="sheen" aria-hidden="true"></span>
                    {/if}
                    {#if step.says === undefined}
                        {@render icon(CHECK, 2.8)}{@render word(words["bid.hold"])}
                    {:else}
                        {@render icon(UP, 2.4)}{@render word(step.says)}
                    {/if}
                </button>
            {/if}
            {#if pick !== null}
                <button
                    type="button"
                    class="button button-brass"
                    onclick={() => {
                        void bid.plan(limitAt(bar, pick));
                    }}
                >
                    {@render word(`${words["bid.upTo"]} ${String(pick)}`)}
                </button>
            {/if}
        </div>
        {#if bid.open}
            <div class="scale" role="group" aria-label={words["bid.allValues"]}>
                <div class="view" {@attach openAtStanding}>
                    {#each bar.scale as each (each.value)}
                        <button
                            type="button"
                            class="v"
                            class:gone={each.gone}
                            class:at={each.standing}
                            class:over={each.overHand}
                            class:mine={each.mine}
                            class:pick={each.value === pick}
                            aria-pressed={each.value === pick}
                            disabled={each.gone}
                            onfocus={centresForTheKeyboard}
                            onpointerdown={() => {
                                bid.press(each);
                            }}
                            onpointerup={release}
                            onpointerleave={release}
                            onpointercancel={release}
                            onclick={(event) => {
                                bid.tap(each, event.detail);
                            }}
                        >
                            {@render suit(each.game)}<b>{each.value}</b>
                            {#if each.holdHint}
                                <span class="hint" aria-hidden="true">{@render word(words["bid.pressAndHold"])}</span>
                            {/if}
                            {#if each.value === bid.held}
                                <i class="hold" {@attach fillsWhileHeld}></i>
                            {/if}
                        </button>
                    {/each}
                </div>
            </div>
        {/if}
        <div class="bid-chips">
            <button
                type="button"
                class="button button-glass"
                class:lit={bar.passAhead}
                aria-pressed={bar.passAhead}
                disabled={bar.onTurn && bid.disabled}
                onclick={() => {
                    bid.tapPass(bar, passAheadTap(bar));
                }}
            >
                {@render icon(CROSS, 2.8)}{@render word(words["bid.pass"])}
            </button>
            {#each bar.chips as chip (chip.value)}
                <button
                    type="button"
                    class="bid-chip"
                    class:lit={chip.lit}
                    class:gone={chip.gone}
                    class:rest={bar.passAhead}
                    aria-pressed={chip.lit}
                    aria-label={`${words["bid.upTo"]} ${String(chip.value)}`}
                    disabled={chip.gone}
                    onclick={() => {
                        void bid.plan(chipTap(bar, chip.value));
                    }}
                >
                    {@render suit(chip.game)}<b>{chip.value}</b>
                </button>
            {/each}
            <button
                type="button"
                class="bid-chip more"
                class:lit={bid.open}
                aria-expanded={bid.open}
                aria-label={words["bid.allValues"]}
                onclick={() => {
                    bid.toggleScale();
                }}
            >
                {@render icon(DOTS, 3.4)}
            </button>
        </div>
        <div class="bid-line">
            {#if bar.asked !== null}
                <p class="asks">{@render upTo(bar.asked)}{@render word(words["bid.asked"])}</p>
            {:else if bar.limit !== null}
                {@render upTo(bar.limit)}
                {@render modes(bar.limit)}
                <button
                    type="button"
                    class="clear"
                    aria-label={words["bid.clearLimit"]}
                    onclick={() => {
                        void bid.plan(null);
                    }}
                >
                    {@render icon(CROSS, 2.8)}
                </button>
            {:else if bar.passAhead}
                <span class="said">{@render icon(CROSS, 2.8)}{@render word(words["bid.passAhead"])}</span>
            {:else if bid.back !== null}
                <span class="said" aria-hidden="true">{@render icon(CHECK, 2.8)}{@render word(bid.sentence)}</span>
            {/if}
        </div>
    </div>
{:else if part.passed !== null}
    {@const passed = part.passed}
    <div class="bid">
        <div class="bid-line dim">
            {@render upTo(passed)}
            {@render modes(passed)}
        </div>
    </div>
{/if}
