import { takenBack } from "#lib/bidBar.ts";
import { keyWord } from "#lib/kontra.ts";
import { words } from "#lib/words.ts";
import { throwReaction, type Reaction } from "../../routes/(start)/reaction.ts";
import {
    sayKontra,
    sayNoWord,
    setAuctionPlan,
    takeAuctionStep,
    type AuctionAction,
    type Card,
    type PlanChoice,
    type PlanKind,
    type Outcome,
    type Table,
    type Word,
} from "../../routes/(start)/tables.ts";
import {
    answerQuestion,
    chairTalk,
    copyLinkAndSay,
    dropQuestion,
    standFromTable,
    tapFreeChair,
} from "./chairTalk.svelte.ts";
import { lookAtLastTrick, stopLooking } from "#lib/stage.svelte.ts";
import { sendCard, tapCard } from "./playTalk.svelte.ts";
import { sendStep, stepIsUnderWay } from "./stepSent.svelte.ts";
import { weiter } from "../../routes/(start)/seriesCommands.ts";

/** What a person may do at the table through a look. */
export interface TableIntents {
    tap(object: Reaction): void;
}

/** A plan the table took: the plan it took back, and the version its answer brought. */
export interface PlanSet {
    readonly takenBack: PlanKind | null;
    readonly version: number;
}

/** What a seated person says in the auction: a step now, or a plan for the turns to come. */
export interface AuctionIntents {
    /** A bid, hold, pass or play; whether the table took it. A refusal writes the table's note. */
    step: (action: AuctionAction, value?: number) => Promise<boolean>;
    /** A limit, „Weg“ ahead or a plan taken back; none when the table refused it, which writes its note. */
    plan: (choice: PlanChoice) => Promise<PlanSet | null>;
}

/** The words a viewer says before her card: the word the table offers her, or that she gives it up. */
export interface KontraIntents {
    /** Says the word the table offers; nothing while a step is under way. A refusal writes the table's note. */
    say: () => void;
    /** Gives up the word the first card waits on; nothing while a step is under way. A refusal writes the table's note. */
    decline: () => void;
}

/** What a person may do at a table whose look draws the whole surface. */
export interface SurfaceIntents extends TableIntents {
    auction: AuctionIntents;
    /** A tap on a free chair: the person sits, or is asked first while a hand runs. */
    sit: (seat: number) => void;
    /** The yes to the question the tap asked. */
    answer: (seat: number) => void;
    /** The no to the question. */
    decline: () => void;
    /** The person leaves her chair. */
    stand: () => void;
    /** A tap on a playable card: it lifts, a tap on another moves the lift, and a tap on the lifted card plays it. */
    lift: (card: Card) => void;
    /** A card moved up past the threshold plays at once; false when the play was refused and the card stays. */
    play: (card: Card) => Promise<boolean>;
    /** The Kontra and Re words. */
    kontra: KontraIntents;
    /** „Weiter“, or „Neue Serie“ after the series' last game: the person is ready for the next deal. */
    weiter: () => void;
    /** The table's link goes to the clipboard, and the table says whether it did. */
    copyLink: () => void;
    /** The last trick lies open, face up, as the pile of the seat that took it holds it. */
    showLastTrick: (takerSeat: number) => void;
    /** The last trick goes back to its pile. */
    hideLastTrick: () => void;
}

// A refused play says so in the table's note, which the announcement reads.
function tellOnTheNote(note: string): void {
    chairTalk.note = note;
}

// A refused or failed throw changes nothing, so a tap waits on no answer.
export function tableIntents(id: string): TableIntents {
    return {
        tap(object) {
            void throwReaction(id, object);
        },
    };
}

/** The auction commands of a table, for the version it stands at now. */
export function auctionIntents(table: Table): AuctionIntents {
    return {
        async step(action, value) {
            chairTalk.note = "";
            const answer = await takeAuctionStep(table.id, crypto.randomUUID(), table.version, action, value);
            if (answer.kind === "table") return true;
            chairTalk.note = words["table.commandFailed"];
            return false;
        },
        async plan(choice) {
            const taken = takenBack(table, choice);
            chairTalk.note = "";
            const answer = await setAuctionPlan(table.id, crypto.randomUUID(), choice);
            if (answer.kind === "table") return { takenBack: taken, version: answer.table.version };
            chairTalk.note = words["table.commandFailed"];
            return null;
        },
    };
}

// A double tap sends one request: a step sent from this version stays under way until a newer version arrives.
function kontraIntents(table: Table): KontraIntents {
    const send = (request: () => Promise<Outcome>): void => {
        if (!stepIsUnderWay(table)) void sendStep(table, request());
    };
    return {
        say: () => {
            send(() => sayKontra(table.id, table.version, crypto.randomUUID(), keyWord(table) as Word));
        },
        decline: () => {
            send(() => sayNoWord(table.id, table.version, crypto.randomUUID()));
        },
    };
}

/** The intents of a table's whole surface, which act on the table as the look draws it. */
export function surfaceIntents(table: Table): SurfaceIntents {
    return {
        ...tableIntents(table.id),
        auction: auctionIntents(table),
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
        lift: (card) => {
            tapCard(table.id, table, card, tellOnTheNote);
        },
        play: (card) => sendCard(table.id, table, card, tellOnTheNote),
        kontra: kontraIntents(table),
        weiter: () => {
            void sendStep(table, weiter(table.id, table));
        },
        copyLink: () => {
            void copyLinkAndSay(table.id);
        },
        showLastTrick: lookAtLastTrick,
        hideLastTrick: stopLooking,
    };
}
