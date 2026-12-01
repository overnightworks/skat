import type { MarkedPart } from "overnightworks-design";
import { bidLineOfGameDeclaredInTheStage, gameInPlay } from "#lib/playView.ts";
import { declarerAndBid } from "#lib/auctionMarks.ts";
import { firstCardWait, plaqueLine } from "#lib/kontra.ts";
import { handWaits } from "#lib/openChair.ts";
import { ramschPlaque } from "#lib/ramschView.ts";
import { bockLine } from "#lib/tableRules.ts";
import { words } from "#lib/words.ts";
import { gameLabel, isSuitGame, type Suit, type Table } from "../../routes/(start)/tables.ts";

/** What a Ramsch adds to its name: the pushes with their factor, and who acts while the stage runs. */
export interface RamschSummary {
    readonly pushes: string | null;
    readonly factor: string | null;
    readonly acting: string | null;
}

/** The game in play, or the Ramsch, as one short plaque says it to every viewer. */
export interface SummaryScene {
    /** The game with its levels, or „Ramsch“. */
    readonly name: string;
    readonly announcement: string | null;
    /** The suit whose sign stands beside a suit game's name. */
    readonly sign: Suit | null;
    /** Who plays at which bid. */
    readonly declarer: string | null;
    /** The bid of a game that no bid or play word declared. */
    readonly stageBid: string | null;
    /** The last Kontra or Re word with the factor the words make. */
    readonly kontra: readonly MarkedPart<"factor">[] | null;
    readonly bock: readonly MarkedPart<"factor">[] | null;
    readonly ramsch: RamschSummary | null;
    /** Whom the first card waits on for a word. */
    readonly firstCardWait: string | null;
    /** The hand waits for a player to sit down. */
    readonly waitsForSitter: string | null;
}

/** The summary of the running game or Ramsch; none before the game is declared and while no card is led for it. */
export function summaryScene(table: Table): SummaryScene | null {
    const inPlay = gameInPlay(table);
    const ramsch = ramschPlaque(table);
    if (inPlay === null && ramsch === null) return null;
    const label = inPlay === null ? null : gameLabel(inPlay.declaration);
    const stageBid = inPlay === null ? null : bidLineOfGameDeclaredInTheStage(table);
    return {
        name: label?.name ?? words["table.ramsch"],
        announcement: label?.announcement ?? null,
        sign: inPlay !== null && isSuitGame(inPlay.declaration.game) ? inPlay.declaration.game : null,
        declarer: inPlay === null || stageBid !== null ? null : declarerAndBid(table),
        stageBid,
        kontra: plaqueLine(inPlay?.playing.kontra ?? null),
        bock: inPlay === null ? null : bockLine(table.bock),
        ramsch: ramsch === null ? null : { pushes: ramsch.pushes, factor: ramsch.factor, acting: ramsch.acting },
        firstCardWait: firstCardWait(table)?.text ?? null,
        waitsForSitter: handWaits(table.hand) ? words["table.waitingForPlayers"] : null,
    };
}
