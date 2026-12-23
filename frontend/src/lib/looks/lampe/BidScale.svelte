<script lang="ts">
    import { flagsAt, type BidBar } from "#lib/bidBar.ts";
    import PinMark from "#lib/looks/lampe/PinMark.svelte";
    import type { BidChoice } from "#lib/table/scene.ts";
    import { fillsWhileHeld, scaleKeyHandlers } from "#lib/table/scaleKeys.ts";
    import SuitMark from "#lib/table/SuitMark.svelte";
    import { words } from "#lib/words.ts";

    // The scale of every valid bid with what his cards reach underlaid in green and flagged with its game.
    const {
        bar,
        bid,
        pick,
        standingMark,
    }: { bar: BidBar; bid: BidChoice; pick: number | null; standingMark: string | null } = $props();

    const standing = $derived(bar.scale.find((each) => each.standing)?.value ?? null);

    // The values are drawn one frame after the hand, so that the hand's own frame stays short: the first callback still
    // belongs to that frame, so they wait for the second.
    let drawn = $state(false);
    $effect(() => {
        let frame = requestAnimationFrame(() => {
            frame = requestAnimationFrame(() => {
                drawn = true;
            });
        });
        return () => {
            cancelAnimationFrame(frame);
        };
    });

    // The scale lies where the auction stands, with the values just bid still in sight, and follows it as it moves.
    function atTheStanding(standing: number | null) {
        return (view: HTMLElement): void => {
            const at = view.querySelector(standing === null ? ".v" : ".v.at") as HTMLElement;
            view.scrollLeft = at.offsetLeft - 2 * at.offsetWidth;
        };
    }
</script>

<div class="scale" role="group" aria-label={words["bid.allValues"]}>
    {#if drawn}
        <div class="view" {@attach atTheStanding(standing)}>
            {#each bar.scale as each (each.value)}
                {@const flags = flagsAt(bar, each.value)}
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
                    {...scaleKeyHandlers(bid, each)}
                >
                    <b>{each.value}</b>
                    {#if flags.length > 0 || each.mine}
                        <span class="marks" aria-hidden="true">
                            {#each flags as game (game)}
                                <SuitMark {game} />
                            {/each}
                            {#if each.mine}<PinMark />{/if}
                        </span>
                    {/if}
                    {#if each.standing && standingMark !== null}
                        <i class="by" aria-hidden="true">{standingMark}</i>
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
    {/if}
</div>
