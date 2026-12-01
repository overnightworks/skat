import type { Outcome, Table } from "../../routes/(start)/tables.ts";
import { sendSeatCommand } from "./chairTalk.svelte.ts";

/** The version a step was sent from: the key that sent it stays off until a newer version arrives or the step fails. */
export const stepSent = $state<{ fromVersion: number | null }>({ fromVersion: null });

/** Whether a step sent from this table's version is still under way. */
export function stepIsUnderWay(table: Table): boolean {
    return stepSent.fromVersion === table.version;
}

/** Sends the step, which is under way from the tap until the stream brings a newer version; only a refusal ends it sooner. */
export async function sendStep(table: Table, command: Promise<Outcome>): Promise<void> {
    stepSent.fromVersion = table.version;
    if ((await sendSeatCommand(command)).kind !== "table") stepSent.fromVersion = null;
}

/** No step is under way, as on a table the page has just opened or left. */
export function resetStepSent(): void {
    stepSent.fromVersion = null;
}
