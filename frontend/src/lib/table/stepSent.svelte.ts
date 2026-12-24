import type { Outcome, Table } from "../../routes/(start)/tables.ts";
import { sendSeatCommand } from "./chairTalk.svelte.ts";

/** The version a step was sent from: the key that sent it stays off until a newer version arrives or the step ends. */
export const stepSent = $state<{ fromVersion: number | null }>({ fromVersion: null });
let stepsSent = 0;

/** Whether a step sent from this table's version is still under way. */
export function stepIsUnderWay(table: Table): boolean {
    return stepSent.fromVersion === table.version;
}

/**
 * Sends the step, which is under way from the tap until the stream brings a newer version. A refusal ends it sooner, as
 * does an answer with the version it was sent from, since no newer one will come.
 */
export async function sendStep(table: Table, command: Promise<Outcome>): Promise<void> {
    const step = ++stepsSent;
    stepSent.fromVersion = table.version;
    const outcome = await sendSeatCommand(command);
    const newerComes = outcome.kind === "table" && outcome.table.version > table.version;
    if (step === stepsSent && !newerComes) stepSent.fromVersion = null;
}

/** No step is under way, as on a table the page has just opened or left. */
export function resetStepSent(): void {
    stepSent.fromVersion = null;
}
