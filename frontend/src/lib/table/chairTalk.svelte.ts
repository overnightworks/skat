import { handWaits } from "#lib/openChair.ts";
import type { SeatRefusal } from "#lib/seatRefusal.ts";
import { words } from "#lib/words.ts";
import {
    copyTableLink,
    shareTableLink,
    sitDown,
    standUp,
    type Outcome,
    type Table,
} from "../../routes/(start)/tables.ts";
import { sitStep } from "./choice.ts";

export const TAKEN_NOTICE_MILLISECONDS = 4000;

/** What a person is told and asked about sitting and standing: the chair whose tap asks first, who got a taken chair, why a chair was refused, and what could not be sent. The page's own controls write their notes here too. */
export const chairTalk = $state<{
    asking: number | null;
    taken: string | null;
    refusal: SeatRefusal | null;
    note: string;
}>({
    asking: null,
    taken: null,
    refusal: null,
    note: "",
});

let takenTimer: ReturnType<typeof setTimeout> | undefined;

/** No question, no notice: as on a table the page has just opened or left. */
export function resetChairTalk(): void {
    chairTalk.asking = null;
    chairTalk.taken = null;
    chairTalk.refusal = null;
    chairTalk.note = "";
    clearTimeout(takenTimer);
}

/** The question goes as soon as the hand has no open chair to sit in. */
export function settleQuestion(table: Table): void {
    if (!handWaits(table.hand)) chairTalk.asking = null;
}

export function dropQuestion(): void {
    chairTalk.asking = null;
}

/**
 * Sends a seat command and tells what came of it: a chair that was taken says who holds it now, a chair refused says
 * why, a command that could not be sent says so. A seated or freed chair reaches this page through its stream like every other page's, so the
 * answer's table never replaces the streamed view.
 */
export async function sendSeatCommand(command: Promise<Outcome>): Promise<Outcome> {
    chairTalk.note = "";
    chairTalk.taken = null;
    chairTalk.refusal = null;
    const answer = await command;
    if (answer.kind === "taken") {
        chairTalk.taken = answer.holder;
        clearTimeout(takenTimer);
        takenTimer = setTimeout(() => (chairTalk.taken = null), TAKEN_NOTICE_MILLISECONDS);
    } else if (answer.kind === "refused") {
        chairTalk.refusal = answer.refusal;
    } else if (answer.kind !== "table") {
        chairTalk.note = words["table.commandFailed"];
    }
    return answer;
}

/** A tap on a free chair: it sits at once or asks first. */
export function tapFreeChair(table: Table, seat: number): void {
    if (sitStep(table, seat) === "ask") chairTalk.asking = seat;
    else void sendSeatCommand(sitDown(table.id, seat, crypto.randomUUID()));
}

/** The yes to the question: the person sits in the chair she was asked about. */
export function answerQuestion(table: Table, seat: number): void {
    void sendSeatCommand(sitDown(table.id, seat, crypto.randomUUID()));
    dropQuestion();
}

export function standFromTable(table: Table): void {
    void sendSeatCommand(standUp(table.id, crypto.randomUUID()));
}

/** Copies the table's link and says whether it worked, as a seat command says what came of it. */
export async function copyLinkAndSay(tableId: string): Promise<void> {
    chairTalk.note = (await copyTableLink(tableId)) ? words["table.linkCopied"] : words["table.linkCopyFailed"];
}

/** Shares the table's link where the browser offers a share sheet and copies it otherwise, saying so; a share the person cancels says nothing. */
export async function inviteAndSay(tableId: string): Promise<void> {
    chairTalk.note = "";
    if ((await shareTableLink(tableId)) === "unavailable") await copyLinkAndSay(tableId);
}
