<script lang="ts">
    import {
        changeableSettingsOf,
        nextSeriesLine,
        seriesEndAnswerBy,
        takenBackLine,
        type StandingsView,
    } from "#lib/series.ts";
    import {
        cancelNextSeries,
        nextSeries,
        openNextSeries,
        reopenFromNewerSettings,
        saveNextSeries,
    } from "#lib/table/nextSeries.svelte.ts";
    import NextSeriesLine from "#lib/table/NextSeriesLine.svelte";
    import NextSeriesSheet from "#lib/table/NextSeriesSheet.svelte";
    import AnswerClock from "#lib/ui/AnswerClock.svelte";
    import Standings from "#lib/ui/Standings.svelte";
    import { seriesNumberOf } from "../../routes/(start)/seriesCommands.ts";
    import type { OptionsRequest, Outcome, Table } from "../../routes/(start)/tables.ts";

    // The series' end: the standings with the next series' settings under them, which a seated member opens to change
    // in a sheet whose save `seat` sends for the series it was opened at, and on a pill of its own below them the minute
    // a silent seat has left before the table ends.
    const {
        id,
        table,
        view,
        seat,
    }: { id: string; table: Table; view: StandingsView; seat: (command: Promise<Outcome>) => Promise<Outcome> } =
        $props();
    const nextLine = $derived(nextSeriesLine(table));
    const answerBy = $derived(seriesEndAnswerBy(table));
    const changeable = $derived(changeableSettingsOf(table));
    const changing = $derived(nextSeries.changing);

    $effect(() => {
        reopenFromNewerSettings(table);
    });

    // The sheet is closed with the standings, so the next series' end never opens it again.
    $effect(() => cancelNextSeries);
</script>

<Standings {view}>
    {#if nextLine !== null}
        <NextSeriesLine
            line={nextLine}
            onchange={changeable === null
                ? undefined
                : () => {
                      openNextSeries(table, changeable);
                  }}
        />
    {/if}
</Standings>
{#if answerBy !== null}
    <div class="plaque ask timer"><AnswerClock until={answerBy} ends /></div>
{/if}
{#if changing !== null && changing.series === seriesNumberOf(table) && changeable !== null}
    {@const { initial, changed } = changing}
    {#key initial.revision}
        <NextSeriesSheet
            {initial}
            settingsChanged={changed}
            {answerBy}
            takenBack={takenBackLine(table)}
            save={(commandId: string, length: number, options: OptionsRequest | undefined) =>
                saveNextSeries(id, seat, commandId, length, options)}
            oncancel={cancelNextSeries}
        />
    {/key}
{/if}
