import { mayDeclareGrandHand, pushStage, type PushStage } from "#lib/pushView.ts";
import { SKAT_SIZE } from "#lib/wire.ts";
import type { Table } from "../../routes/(start)/tables.ts";

/** What the tray of the stage before a Ramsch draws: the choice to take or push, or the two cards put back. */
export interface PushScene {
    readonly stage: PushStage;
    /** The table lets the seat on turn declare a Grand Hand beside taking and pushing. */
    readonly grandHand: boolean;
    /** How many cards the seat picked for the skat. */
    readonly picked: number;
    /** The put-back may be sent: two are picked and no step is under way. */
    readonly mayPutBack: boolean;
    /** A step sent from this version is under way, so no key takes a tap. */
    readonly busy: boolean;
}

/** The tray of the seat on turn in the stage before a Ramsch; none for everyone else and once the stage is over. */
export function pushScene(table: Table, picked: number, busy: boolean): PushScene | null {
    const stage = pushStage(table);
    if (stage === null) return null;
    return { stage, grandHand: mayDeclareGrandHand(table), picked, mayPutBack: !busy && picked === SKAT_SIZE, busy };
}
