import type { MarkedPart } from "overnightworks-design";
import {
    bidLineOfGameDeclaredInTheStage,
    gameInPlay,
    sideNames,
    type GameInPlay,
    type SideNames,
} from "#lib/playView.ts";
import { declarerAndBid, declarerName } from "#lib/auctionMarks.ts";
import { firstCardWait, plaqueLine } from "#lib/kontra.ts";
import { handWaits } from "#lib/openChair.ts";
import { demandedWord } from "#lib/result.ts";
import { ramschPlaque } from "#lib/ramschView.ts";
import { bockLine } from "#lib/tableRules.ts";
import { words } from "#lib/words.ts";
import { gameLabel, isSuitGame, type Sides, type Suit, type Table } from "../../routes/(start)/tables.ts";

/** What a Ramsch adds to its name: the pushes with their factor, and who acts while the stage runs. */
export interface RamschSummary {
    readonly pushes: string | null;
    readonly factor: string | null;
    readonly acting: string | null;
}

/** Both sides' card points of the tricks completed so far, with the names each side goes by for the viewer. */
export interface RunningPoints {
    readonly sides: SideNames;
    readonly points: Sides;
}

/** A line about one player with the name apart from the words around it, so that a narrow plaque can cut it alone. */
export interface NamedLine {
    readonly before: string;
    readonly name: string;
    readonly after: string;
}

/** The game in play, or the Ramsch, as one short plaque says it to every viewer. */
export interface SummaryScene {
    /** The game with its levels, or „Ramsch“. */
    readonly name: string;
    readonly announcement: string | null;
    /** The suit whose sign stands beside a suit game's name. */
    readonly sign: Suit | null;
    /** Who plays at which bid. */
    readonly declarer: NamedLine | null;
    /** The bid of a game that no bid or play word declared. */
    readonly stageBid: string | null;
    /** The last Kontra or Re word with the factor the words make. */
    readonly kontra: readonly MarkedPart<"factor">[] | null;
    readonly bock: readonly MarkedPart<"factor">[] | null;
    /** The points the table counts while the game runs; none in a Ramsch and where the table sends none. */
    readonly points: RunningPoints | null;
    readonly ramsch: RamschSummary | null;
    /** Whom the first card waits on for a word. */
    readonly firstCardWait: string | null;
    /** The hand waits for a player to sit down. */
    readonly waitsForSitter: string | null;
}

type GameSummary = Pick<
    SummaryScene,
    "name" | "announcement" | "sign" | "declarer" | "stageBid" | "kontra" | "bock" | "points"
>;

const NO_GAME: GameSummary = {
    name: words["table.ramsch"],
    announcement: null,
    sign: null,
    declarer: null,
    stageBid: null,
    kontra: null,
    bock: null,
    points: null,
};

function playedBy(table: Table): NamedLine | null {
    const line = declarerAndBid(table);
    if (line === null) return null;
    // The line is only said where the declarer has a name.
    const name = declarerName(table) as string;
    const at = line.indexOf(name);
    return { before: line.slice(0, at), name, after: line.slice(at + name.length) };
}

function gameSummary(table: Table, inPlay: GameInPlay | null): GameSummary {
    if (inPlay === null) return NO_GAME;
    const label = gameLabel(inPlay.declaration);
    const stageBid = bidLineOfGameDeclaredInTheStage(table);
    return {
        name: label.name,
        announcement: inPlay.playing.demanded === "none" ? label.announcement : demandedWord(inPlay.playing.demanded),
        sign: isSuitGame(inPlay.declaration.game) ? inPlay.declaration.game : null,
        declarer: stageBid === null ? playedBy(table) : null,
        stageBid,
        kontra: plaqueLine(inPlay.playing.kontra),
        bock: bockLine(table.bock),
        points:
            inPlay.playing.running_points === null
                ? null
                : { sides: sideNames(table.chairs, inPlay.declarerSeat), points: inPlay.playing.running_points },
    };
}

/** The summary of the running game or Ramsch; none before the game is declared and while no card is led for it. */
export function summaryScene(table: Table): SummaryScene | null {
    const inPlay = gameInPlay(table);
    const ramsch = ramschPlaque(table);
    if (inPlay === null && ramsch === null) return null;
    return {
        ...gameSummary(table, inPlay),
        ramsch: ramsch === null ? null : { pushes: ramsch.pushes, factor: ramsch.factor, acting: ramsch.acting },
        firstCardWait: firstCardWait(table)?.text ?? null,
        waitsForSitter: handWaits(table.hand) ? words["table.waitingForPlayers"] : null,
    };
}
