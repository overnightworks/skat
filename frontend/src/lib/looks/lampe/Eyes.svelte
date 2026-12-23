<script lang="ts">
    import { Marked } from "overnightworks-design";
    import { ALL_POINTS, type SideNames, type Sides } from "#lib/table/scene.ts";
    import { words } from "#lib/words.ts";

    // The card points of both sides, each under the name the viewer knows its side by, on one track with the line at
    // 61 where the game is decided and the marks at 31 and 90 that say Schneider at a glance. The result counts them at
    // the end and the summary while the game runs.
    const { sides, points }: { sides: SideNames; points: Sides } = $props();
</script>

{#snippet side({ text }: { text: string })}<span class="side">{text}</span>{/snippet}
{#snippet typedSide({ text }: { text: string })}<span class="side typed-name">{text}</span>{/snippet}
{#snippet tally({ text }: { text: string })}<span class="tally">{text}</span>{/snippet}

<div class="eyes" role="group" aria-label={words["result.trickPoints"]}>
    <span class="sides">
        <span class="declarer">
            <Marked
                parts={words["result.sidePoints"]({ side: sides.declarer, points: String(points.declarer) })}
                marked={{ side: sides.declarerTyped ? typedSide : side, tally }}
            />
        </span>
        <span class="opponents">
            <Marked
                parts={words["result.sidePoints"]({ side: sides.opponents, points: String(points.opponents) })}
                marked={{ side: sides.opponentsTyped ? typedSide : side, tally }}
            />
        </span>
    </span>
    <span class="track">
        <svg viewBox={`0 0 ${String(ALL_POINTS)} 1`} preserveAspectRatio="none" aria-hidden="true">
            <rect class="declarer" width={points.declarer} height="1" />
            <rect class="opponents" x={ALL_POINTS - points.opponents} width={points.opponents} height="1" />
        </svg>
        <i class="mark m31"></i>
        <i class="win-line"></i>
        <i class="mark m90"></i>
    </span>
</div>
