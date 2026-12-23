<script lang="ts">
    import { Marked } from "overnightworks-design";

    import type { SurfaceIntents } from "#lib/table/intents.ts";
    import type { ResultScene } from "#lib/table/scene.ts";
    import CardFace from "#lib/ui/CardFace.svelte";
    import { words } from "#lib/words.ts";
    import Course from "./Course.svelte";
    import Eyes from "./Eyes.svelte";

    // The end of a game as one sheet on the felt: the word and the score first, then the game with its tags, the eyes,
    // the reckoning step by step and each seat's gain, then the game's course trick by trick, and under them the
    // switch that says „Weiter“ for every result and the key that goes on. The look decides nothing: every line, its
    // order of steps and the state of the key come from the scene, and the sheet holds no live region because the
    // table says the result once through its announcement.
    const { result, intents }: { result: ResultScene; intents: Pick<SurfaceIntents, "weiter" | "always"> } = $props();

    const card = $derived(result.card);
    const view = $derived(card.view);
    const lost = $derived(card.kind === "declared" ? !card.view.good : card.view.lost);
    // The score stands red when the viewer's side lost the game, or when a Ramsch's value is a loss.
    const loss = $derived(card.kind === "declared" ? !card.view.good : card.view.loss);
    const rows = $derived(card.view.rows);
</script>

{#snippet suitSign(suit: string)}
    <svg class={`sign ${suit}`} viewBox="0 0 100 100" focusable="false" aria-hidden="true">
        <use href={`#suit-${suit}`} />
    </svg>
{/snippet}

{#snippet typedName({ text }: { text: string })}<span class="typed-name">{text}</span>{/snippet}
{#snippet plain({ text }: { text: string })}{text}{/snippet}

<section class="result" class:lost aria-label={result.name} data-kind={card.kind}>
    <div class="report">
        <div class="summary">
            <div class="verdict">
                <h2 class="word">
                    {#if card.kind === "declared" || card.view.mark !== null}
                        {@const tick = card.kind === "declared" ? card.view.good : card.view.mark === "tick"}
                        <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                            <path d={tick ? "M5 12.5l4.5 4.5L19 7" : "M6 6l12 12M18 6L6 18"} />
                        </svg>
                    {/if}
                    <span>{view.word}</span>
                </h2>
                <p class="score" class:loss>
                    {#if card.kind === "declared" && card.view.doubled}
                        <span class="twice">×2</span>
                    {/if}
                    <b class="value">{view.score}</b>
                </p>
            </div>

            <p class="game-line">
                {#if card.kind === "declared"}
                    {#if card.view.suit !== null}
                        {@render suitSign(card.view.suit)}
                    {/if}
                    <span class="game-name">
                        <Marked parts={card.view.gameLineParts} marked={{ declarer: typedName, game: plain }} />
                    </span>
                    {#if card.view.stamp !== null}
                        {@const stamp = card.view.stamp}
                        <span class="stamp">
                            {#if stamp.face !== null}
                                <span class="by typed-name" aria-hidden="true">{stamp.face}</span>
                            {/if}
                            <span>{stamp.word}</span>
                        </span>
                    {/if}
                {:else}
                    <svg class="sign" viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                        <path d="M12 4v10M7 10l5 5 5-5M5 20h14" />
                    </svg>
                    <span class="game-name">{words["game.ramsch"]}</span>
                {/if}
            </p>
            {#if card.kind === "declared" && card.view.missed !== null}
                <p class="note missed">{card.view.missed}</p>
            {/if}

            {#if result.chips.length > 0}
                <ul class="chips">
                    {#each result.chips as chip (chip.word)}
                        <li class="chip" class:ticked={chip.ticked}>
                            {#if chip.ticked}
                                <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                                    <path d="M5 12.5l4.5 4.5L19 7.5" />
                                </svg>
                            {/if}
                            <span>{chip.word}</span>
                        </li>
                    {/each}
                </ul>
            {/if}

            {#if result.deciding !== null}
                <div class="deciding" role="group" aria-label={result.deciding.name}>
                    {#each result.deciding.cards as dealt (dealt.seat)}
                        <span class="dealt" class:took={dealt.took} data-seat={dealt.seat}>
                            <span class="face" role="img" aria-label={dealt.name}>
                                <CardFace card={dealt.card} />
                                {#if dealt.seal !== null}
                                    <span class={`seal ${dealt.seal}`} aria-hidden="true">
                                        <svg viewBox="0 0 24 24" focusable="false">
                                            <path class="tick" d="M5 12.5l4.5 4.5L19 7.5" />
                                            <path class="cross" d="M7 7l10 10M17 7L7 17" />
                                        </svg>
                                    </span>
                                {/if}
                            </span>
                            <span class="player" class:typed-name={dealt.typed} aria-hidden="true">{dealt.player}</span>
                        </span>
                    {/each}
                </div>
            {/if}

            {#if card.kind === "declared" && card.view.points !== null}
                <Eyes sides={card.view.sides} points={card.view.points} />
            {/if}

            <div class="reckoning">
                {#if card.kind === "declared"}
                    {#if card.view.equation !== null}
                        {@const equation = card.view.equation}
                        <p class="eq">
                            {#if equation.multiplier !== null}
                                <span>{equation.multiplier}</span>
                                <i>×</i>
                            {/if}
                            {#if card.view.suit !== null}
                                {@render suitSign(card.view.suit)}
                            {:else}
                                <span>{card.view.gameWord}</span>
                            {/if}
                            {#if equation.base !== null}
                                <span>{equation.base}</span>
                            {/if}
                            {#if equation.product !== null}
                                <i>=</i>
                                <b>{equation.product}</b>
                            {/if}
                        </p>
                    {/if}
                    {#if card.view.raise !== null}
                        <p class="note raise">{card.view.raise}</p>
                    {/if}
                    {#if card.view.doublings.length > 0}
                        <ul class="chips doublings">
                            {#each card.view.doublings as doubling (doubling)}
                                <li class="chip ticked">
                                    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                                        <path d="M5 12.5l4.5 4.5L19 7.5" />
                                    </svg>
                                    <span>{doubling}</span>
                                </li>
                            {/each}
                        </ul>
                    {/if}
                    <p class="steps">
                        <b class:typed-name={card.view.list.sideTyped}>{card.view.list.side}</b>
                        {#each card.view.list.steps as step (step)}
                            <span>{step}</span>
                        {/each}
                        {#if card.view.list.share !== null}
                            <span>{card.view.list.share}</span>
                        {/if}
                    </p>
                {:else}
                    <p class="eq"><span>{card.view.eyes}</span></p>
                    <p class="steps counts">
                        {#each card.view.counts as count (count.seat)}
                            <span>
                                {#if count.strong}
                                    <b>{count.text}</b>
                                {:else}
                                    {count.text}
                                {/if}
                            </span>
                        {/each}
                    </p>
                {/if}
            </div>

            <div class="gains">
                {#each rows as row (row.seat)}
                    <div class="gain" class:win={row.won} data-seat={row.seat}>
                        <span class="dot typed-name" aria-hidden="true">{row.initial}</span>
                        <span class="player-name">
                            <span class:typed-name={row.typed}>{row.name}</span>{#if row.gone}<em>
                                    {words["table.seriesGone"]}
                                </em>{/if}
                        </span>
                        <span class="amount" class:minus={row.gain <= 0}>{row.gainText}</span>
                    </div>
                {/each}
            </div>
        </div>
        {#if result.course !== null}
            <section class="course-part" aria-label={result.course.name}>
                <h3>{result.course.name}</h3>
                <Course course={result.course.course} />
            </section>
        {/if}
    </div>

    {#if result.weiter !== null}
        {@const weiter = result.weiter}
        <div class="actions">
            {#if result.always !== null}
                <label class="switch">
                    <input
                        type="checkbox"
                        checked={result.always.on}
                        onchange={(event) => {
                            intents.always(event.currentTarget.checked);
                        }}
                    />
                    <span aria-hidden="true"></span>
                    {result.always.name}
                </label>
            {/if}
            {#if weiter.kind === "tap"}
                <button type="button" class="weiter" disabled={!weiter.pressable} onclick={intents.weiter}>
                    <svg viewBox="0 0 24 24" focusable="false" aria-hidden="true">
                        <path d="M5 12.5l4.5 4.5L19 7" />
                    </svg>
                    <!-- eslint-disable-next-line @typescript-eslint/no-unnecessary-template-expression -- a bare {weiter.word} compiles to a `?? ""` branch no word can take -->
                    {`${weiter.word}`}
                </button>
            {:else}
                <p class="waiting">
                    <span>{weiter.text}</span>
                    <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
                </p>
            {/if}
        </div>
    {/if}
</section>
