import { takenBack } from "#lib/bidBar.ts";
import { answerGiveUp, giveUp, playOpen, shorten, type GiveUpAnswer } from "#lib/giveUp.ts";
import { keyWord } from "#lib/kontra.ts";
import { words } from "#lib/words.ts";
import { throwReaction, type Reaction } from "../../routes/(start)/reaction.ts";
import {
    answerAbort,
    sayKontra,
    sayNoWord,
    setAuctionPlan,
    takeAuctionStep,
    takeDeclaringStep,
    takePushingStep,
    type AbortAnswer,
    type AuctionAction,
    type Card,
    type DeclaringStep,
    type Game,
    type PlanChoice,
    type PlanKind,
    type PushingStep,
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
import { declareTalk, choose, pick, playHand, tick } from "./declareTalk.svelte.ts";
import { declarationOf, type GameLevel } from "./declaring.ts";
import { endDealing, lookAtLastTrick, stopLooking } from "#lib/stage.svelte.ts";
import { markAhead, sendCard, tapCard } from "./playTalk.svelte.ts";
import { back, closeList, openGame, openList } from "./seriesList.svelte.ts";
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

/** What a seated person does to end a hand early, or answers to a request that asks the table. */
export interface EarlyEndIntents {
    /** The viewer gives up. */
    giveUp: () => void;
    /** The declarer asks to shorten the game. */
    shorten: () => void;
    /** An opponent plays open. */
    playOpen: () => void;
    /** The viewer votes to abort the hand while a chair is open. */
    abort: () => void;
    answerGiveUp: (answer: GiveUpAnswer) => void;
    answerAbort: (answer: AbortAnswer) => void;
}

/** What the declarer does: the steps the table takes from her, and the choices she makes on her page. */
export interface DeclareIntents {
    /** Takes the skat; nothing while a step is under way. A refusal writes the table's note. */
    take: () => void;
    /** Plays Hand: a page step, so nothing is sent. */
    playHand: () => void;
    /** Picks a card for the skat, or puts a picked one back in the hand. */
    pick: (card: Card) => void;
    /** Puts the two picked cards back as the skat; nothing while a step is under way. A refusal writes the table's note. */
    putBack: () => void;
    /** Chooses the game, which clears the levels. */
    choose: (game: Game) => void;
    /** Taps a level of the chosen game. */
    tick: (level: GameLevel) => void;
    /** Declares the chosen game with its levels; nothing while a step is under way. A refusal writes the table's note. */
    declare: () => void;
}

/** What a person does with the series' list: opens and closes it, and opens a game of it or goes back to the list. */
export interface SeriesIntents {
    open: () => void;
    close: () => void;
    /** Opens the sheet of the game with this number, in place of the list. */
    openGame: (number: number) => void;
    back: () => void;
}

/** What the seat on turn does before a Ramsch: the steps the table takes from it; the cards it picks go through `declaring.pick`. */
export interface PushIntents {
    /** Takes the skat; nothing while a step is under way. A refusal writes the table's note. */
    take: () => void;
    /** Pushes the skat on to the next seat; nothing while a step is under way. A refusal writes the table's note. */
    push: () => void;
    /** Declares a Grand Hand; nothing while a step is under way. A refusal writes the table's note. */
    grandHand: () => void;
    /** Puts the two picked cards back as the skat; nothing while a step is under way. A refusal writes the table's note. */
    putBack: () => void;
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
    /** A tap on a card off turn: it is chosen to fall on the viewer's turn, a tap on another moves the choice, and a second tap takes it back. */
    ahead: (card: Card) => void;
    /** The Kontra and Re words. */
    kontra: KontraIntents;
    /** Giving up, shortening, playing open and aborting, and the answers to them. */
    earlyEnd: EarlyEndIntents;
    /** The declarer's steps. */
    declaring: DeclareIntents;
    /** The steps of the seat on turn before a Ramsch. */
    pushing: PushIntents;
    /** „Weiter“, or „Neue Serie“ after the series' last game: the person is ready for the next deal. */
    weiter: () => void;
    /** The table's link goes to the clipboard, and the table says whether it did. */
    copyLink: () => void;
    /** The last trick lies open, face up, as the pile of the seat that took it holds it. */
    showLastTrick: (takerSeat: number) => void;
    /** The last trick goes back to its pile. */
    hideLastTrick: () => void;
    /** The list of the series' games and each game's sheet. */
    series: SeriesIntents;
}

// A refused play says so in the table's note, which the announcement reads.
export function tellOnTheNote(note: string): void {
    chairTalk.note = note;
}

// A key a person holds on the way to another key, which says nothing pressed alone.
const MODIFIER_KEYS: ReadonlySet<string> = new Set(["Shift", "Control", "Alt", "AltGraph", "Meta"]);

/**
 * Ends the deal at once for a tap anywhere on the page or a key press, so every card lies and the bid keys are live;
 * a modifier pressed alone ends nothing. Whatever the tap or the key does besides, it still does. The page listens
 * for both, never a look, and nothing happens while none deals.
 */
export function endDeal(by: PointerEvent | KeyboardEvent): void {
    if (!("key" in by && MODIFIER_KEYS.has(by.key))) endDealing();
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
function sendOnce(table: Table, request: () => Promise<Outcome>): void {
    if (!stepIsUnderWay(table)) void sendStep(table, request());
}

function kontraIntents(table: Table): KontraIntents {
    return {
        say: () => {
            sendOnce(table, () => sayKontra(table.id, table.version, crypto.randomUUID(), keyWord(table) as Word));
        },
        decline: () => {
            sendOnce(table, () => sayNoWord(table.id, table.version, crypto.randomUUID()));
        },
    };
}

function earlyEndIntents(table: Table): EarlyEndIntents {
    const answerTheAbort = (answer: AbortAnswer): void => {
        sendOnce(table, () => answerAbort(table.id, crypto.randomUUID(), answer));
    };
    return {
        giveUp: () => {
            sendOnce(table, () => giveUp(table.id, table.version, crypto.randomUUID()));
        },
        shorten: () => {
            sendOnce(table, () => shorten(table.id, table.version, crypto.randomUUID()));
        },
        playOpen: () => {
            sendOnce(table, () => playOpen(table.id, table.version, crypto.randomUUID()));
        },
        abort: () => {
            answerTheAbort("agree");
        },
        answerGiveUp: (answer) => {
            sendOnce(table, () => answerGiveUp(table.id, table.version, crypto.randomUUID(), answer));
        },
        answerAbort: answerTheAbort,
    };
}

function declareIntents(table: Table): DeclareIntents {
    const send = (step: DeclaringStep): void => {
        sendOnce(table, () => takeDeclaringStep(table.id, table.version, crypto.randomUUID(), step));
    };
    return {
        take: () => {
            send({ action: "take" });
        },
        playHand,
        pick,
        putBack: () => {
            send({ action: "put_back", cards: [...declareTalk.picked] });
        },
        choose,
        tick,
        declare: () => {
            const step = declarationOf(declareTalk);
            if (step !== null) send(step);
        },
    };
}

function pushIntents(table: Table): PushIntents {
    const send = (step: PushingStep): void => {
        sendOnce(table, () => takePushingStep(table.id, table.version, crypto.randomUUID(), step));
    };
    return {
        take: () => {
            send({ action: "take" });
        },
        push: () => {
            send({ action: "push" });
        },
        grandHand: () => {
            send({ action: "grand_hand" });
        },
        putBack: () => {
            send({ action: "put_back", cards: [...declareTalk.picked] });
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
        ahead: markAhead,
        kontra: kontraIntents(table),
        earlyEnd: earlyEndIntents(table),
        declaring: declareIntents(table),
        pushing: pushIntents(table),
        weiter: () => {
            void sendStep(table, weiter(table.id, table));
        },
        copyLink: () => {
            void copyLinkAndSay(table.id);
        },
        showLastTrick: lookAtLastTrick,
        hideLastTrick: stopLooking,
        series: { open: openList, close: closeList, openGame, back },
    };
}
