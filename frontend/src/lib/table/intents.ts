import { throwReaction, type Reaction } from "../../routes/(start)/reaction.ts";
import type { Table } from "../../routes/(start)/tables.ts";
import { answerQuestion, copyLinkAndSay, dropQuestion, standFromTable, tapFreeChair } from "./chairTalk.svelte.ts";

/** What a person may do at the table through a look. */
export interface TableIntents {
    tap(object: Reaction): void;
}

/** What a person may do at a table whose look draws the whole surface. */
export interface SurfaceIntents extends TableIntents {
    /** A tap on a free chair: the person sits, or is asked first while a hand runs. */
    sit: (seat: number) => void;
    /** The yes to the question the tap asked. */
    answer: (seat: number) => void;
    /** The no to the question. */
    decline: () => void;
    /** The person leaves her chair. */
    stand: () => void;
    /** The table's link goes to the clipboard, and the table says whether it did. */
    copyLink: () => void;
}

// A refused or failed throw changes nothing, so a tap waits on no answer.
export function tableIntents(id: string): TableIntents {
    return {
        tap(object) {
            void throwReaction(id, object);
        },
    };
}

/** The intents of a table's whole surface, which act on the table as the look draws it. */
export function surfaceIntents(table: Table): SurfaceIntents {
    return {
        ...tableIntents(table.id),
        sit: (seat) => {
            tapFreeChair(table, seat);
        },
        answer: (seat) => {
            answerQuestion(table, seat);
        },
        decline: dropQuestion,
        stand: () => {
            standFromTable(table);
        },
        copyLink: () => {
            void copyLinkAndSay(table.id);
        },
    };
}
