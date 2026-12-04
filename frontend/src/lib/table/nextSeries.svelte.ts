import { changeableSettingsOf } from "#lib/series.ts";
import { changeNextSettings, seriesNumberOf } from "../../routes/(start)/seriesCommands.ts";
import type { NextSettings, OptionsRequest, Outcome, Table } from "../../routes/(start)/tables.ts";
import type { NextSeriesChange } from "./seriesEnd.ts";

/**
 * What this page holds of the next series' sheet: the one a seated person opened, which stays closed once its series is
 * dealt so that the next series' end never opens it again, and whether a save is under way. The save's own revision
 * arrives on the stream and reads as another seat's save only when the save was refused or sent by another.
 */
export const nextSeries = $state<{ changing: NextSeriesChange | null; saving: boolean }>({
    changing: null,
    saving: false,
});

/** Opens the sheet at the table's series, starting from `initial`. */
export function openNextSeries(table: Table, initial: NextSettings): void {
    nextSeries.changing = { series: seriesNumberOf(table), initial, changed: false };
}

export function cancelNextSeries(): void {
    nextSeries.changing = null;
}

/** Starts the open sheet anew from settings another seat saved meanwhile, which a page calls from an effect that reads the table. */
export function reopenFromNewerSettings(table: Table): void {
    const saved = changeableSettingsOf(table);
    const { changing, saving } = nextSeries;
    if (!saving && changing !== null && saved !== null && saved.revision !== changing.initial.revision) {
        nextSeries.changing = { series: changing.series, initial: saved, changed: true };
    }
}

/**
 * Saves the open sheet's settings for the series it was opened at, through `send`, which carries the seat command. A
 * save the table took closes the sheet; a refusal leaves it open.
 */
export async function saveNextSeries(
    id: string,
    send: (command: Promise<Outcome>) => Promise<Outcome>,
    commandId: string,
    length: number,
    options: OptionsRequest | undefined,
): Promise<Outcome> {
    const { changing } = nextSeries;
    if (changing === null) return { kind: "failed" };
    nextSeries.saving = true;
    try {
        const saved = await send(
            changeNextSettings(id, commandId, changing.series, changing.initial.revision, length, options),
        );
        if (saved.kind === "table") nextSeries.changing = null;
        return saved;
    } finally {
        nextSeries.saving = false;
    }
}
