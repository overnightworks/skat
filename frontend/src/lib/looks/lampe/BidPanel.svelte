<script lang="ts">
    import { chipTap, limitFlipped, limitKey, livePick, passAheadTap, stepWith, type BidLimit } from "#lib/bidBar.ts";
    import type { BidPart } from "#lib/table/auction.ts";
    import { CHECK, QUESTION, UP } from "#lib/table/icons.ts";
    import type { AuctionIntents } from "#lib/table/intents.ts";
    import PathIcon from "#lib/table/PathIcon.svelte";
    import { BidChoice, HOLD_MILLISECONDS } from "#lib/table/scene.ts";
    import StepKey from "#lib/table/StepKey.svelte";
    import SuitMark from "#lib/table/SuitMark.svelte";
    import LockIcon from "#lib/ui/LockIcon.svelte";
    import { words } from "#lib/words.ts";

    // The viewer's bid panel under the lamp: who says, who hears and who waits; one scale of every valid bid with what his
    // cards reach underlaid in green and flagged with its game; and three keys, „Weg“, „bis“ and the one he says next. It
    // holds no live region, since the word of a plan taken back is said where the table says its words. Brass is what he
    // says now or what the table does for him.
    const { part, auction }: { part: BidPart; auction: AuctionIntents } = $props();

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

    // The scale lies where the auction stands, with the values just bid still in sight, and follows it as it moves.
    function atTheStanding(standing: number | null) {
        return (view: HTMLElement): void => {
            const at = view.querySelector(standing === null ? ".v" : ".v.at") as HTMLElement;
            view.scrollLeft = at.offsetLeft - 2 * at.offsetWidth;
        };
    }

    // The clause that stands where the waiting chair is named: his „Weg“ said ahead, a plan just taken back, or the wait.
    function lastClause(part: BidPart): string | null {
        if (part.bar?.passAhead === true) return words["bid.passAhead"];
        return bid.back === null ? (part.strip?.waits ?? null) : bid.sentence;
    }
</script>

{#snippet pin()}
    <svg class="pin" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 22s7-7.2 7-12.2A7 7 0 0 0 5 9.8C5 14.8 12 22 12 22z" />
        <circle cx="12" cy="9.8" r="2.6" />
    </svg>
{/snippet}

{#snippet modeMark(limit: BidLimit)}
    {#if limit.mode === "ask"}
        <PathIcon path={QUESTION} width={2.2} />
    {:else}
        <LockIcon />
    {/if}
{/snippet}

<!-- A limit that stands: its key flips ask and fixed; the mode is named for a reader and shown as the mark. -->
{#snippet badge(limit: BidLimit, reached: boolean, locked: boolean)}
    <button
        type="button"
        class="limit-badge"
        class:reached
        data-mode={limit.mode}
        disabled={locked}
        onclick={() => {
            void bid.plan(limitFlipped(limit));
        }}
    >
        {@render pin()}{reached
            ? words["bid.limitReached"]({ value: String(limit.value) })
            : words["bid.limit"]({ value: String(limit.value) })}
        {@render modeMark(limit)}
        <span class="reader">{limit.mode === "ask" ? words["bid.ask"] : words["bid.fixed"]}</span>
    </button>
{/snippet}

{#snippet clause(text: string)}<span>{text}</span>{/snippet}

{#if part.bar !== null && part.strip !== null}
    {@const bar = part.bar}
    {@const strip = part.strip}
    {@const pick = livePick(bar, bid.picked)}
    {@const step = stepWith(bar, pick)}
    {@const key = limitKey(bar, pick)}
    {@const standing = bar.scale.find((each) => each.standing)}
    {@const last = lastClause(part)}
    <div class="bid">
        <div class="bid-strip">
            <p class="bid-title">
                <b>{strip.says}</b>
                {#if strip.hears !== null}
                    {@render clause(strip.hears)}
                {/if}
                {#if last !== null}
                    {@render clause(last)}
                {/if}
            </p>
            {#if bar.limit !== null}
                {@render badge(bar.limit, bar.limitReached, false)}
            {/if}
        </div>
        <div class="scale" role="group" aria-label={words["bid.allValues"]}>
            <div class="view" {@attach atTheStanding(standing?.value ?? null)}>
                {#each bar.scale as each (each.value)}
                    <button
                        type="button"
                        class="v"
                        class:gone={each.gone}
                        class:at={each.standing}
                        class:reach={!each.overHand}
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
                        <b>{each.value}</b>
                        {#if each.game !== null || each.mine}
                            <span class="marks" aria-hidden="true">
                                <SuitMark game={each.game} />
                                {#if each.mine}{@render pin()}{/if}
                            </span>
                        {/if}
                        {#if each.standing && part.standingMark !== null}
                            <i class="by" aria-hidden="true">{part.standingMark}</i>
                        {/if}
                        {#if each.holdHint}
                            <span class="hint" aria-hidden="true">{words["bid.pressAndHold"]}</span>
                        {/if}
                        {#if each.value === bid.held}
                            <i class="hold" {@attach fillsWhileHeld}></i>
                        {/if}
                    </button>
                {/each}
            </div>
        </div>
        <p class="legend" aria-hidden="true">
            <span class="reaches">{words["bid.handReaches"]}</span>
            <span class="games">
                {#each bar.chips as chip (chip.value)}
                    <span><SuitMark game={chip.game} /><b>{chip.value}</b></span>
                {/each}
            </span>
        </p>
        <div class="bid-keys">
            <button
                type="button"
                class="button button-glass"
                aria-pressed={bar.passAhead}
                disabled={bar.onTurn && bid.disabled}
                onclick={() => {
                    bid.tapPass(bar, passAheadTap(bar));
                }}
            >
                {words["bid.pass"]}
            </button>
            <button
                type="button"
                class="button button-brass"
                aria-pressed={key?.limit === true}
                disabled={key === null}
                onclick={() => {
                    if (key !== null) void bid.plan(chipTap(bar, key.value));
                }}
            >
                {@render pin()}{key === null ? words["bid.upTo"] : `${words["bid.upTo"]} ${String(key.value)}`}
            </button>
            {#if step !== null}
                <StepKey
                    on={!bid.disabled}
                    onclick={() => {
                        void bid.say(step.action, step.value);
                    }}
                >
                    {#if step.says === undefined}
                        <PathIcon path={CHECK} width={2.8} /><span class="says">{words["bid.hold"]}</span>
                        <small aria-hidden="true">{standing?.value}</small>
                    {:else}
                        <PathIcon path={UP} width={2.4} /><span class="says">{step.says}</span>
                        {#if step.value !== bar.step?.value}
                            <small aria-hidden="true">{words["bid.jump"]}</small>
                        {/if}
                    {/if}
                </StepKey>
            {/if}
        </div>
    </div>
{:else if part.passed !== null}
    <div class="bid dim">
        <div class="bid-strip">
            {@render badge(part.passed, false, true)}
        </div>
    </div>
{/if}
