<script lang="ts">
    import AnswerClock from "#lib/ui/AnswerClock.svelte";
    import type { NextSeriesIntents } from "./intents.ts";
    import NextSeriesLine from "./NextSeriesLine.svelte";
    import NextSeriesSheet from "./NextSeriesSheet.svelte";
    import type { NextSeriesPart } from "./seriesEnd.ts";

    // What the series' end says of the next series on a look that draws the whole surface: the line a seated person opens
    // to change, the minute a silent seat has left, and the sheet that changes it. The class names are the look's hooks.
    const { next, intents }: { next: NextSeriesPart; intents: NextSeriesIntents } = $props();
</script>

{#if next.line !== null}
    <NextSeriesLine line={next.line} onchange={next.changeable === null ? undefined : intents.open} />
{/if}
{#if next.answerBy !== null}
    <p class="next-clock"><AnswerClock until={next.answerBy} ends /></p>
{/if}
{#if next.sheet !== null}
    {@const sheet = next.sheet}
    {#key sheet.initial.revision}
        <NextSeriesSheet
            initial={sheet.initial}
            settingsChanged={sheet.changed}
            answerBy={next.answerBy}
            takenBack={sheet.takenBack}
            save={intents.save}
            oncancel={intents.cancel}
        />
    {/key}
{/if}
