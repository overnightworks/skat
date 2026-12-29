import { describe, expect, it } from "vitest";
import { declaringAt, kontraWith, MIDDLEHAND, playing, table } from "#lib/cues.fixtures.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { wordLabel } from "#lib/kontra.ts";
import { words } from "#lib/words.ts";
import type { Bock, Declaring, Hand, Kontra, Table } from "../../routes/(start)/tables.ts";
import { summaryScene } from "./summary.ts";

const DECLARER_BID = 18;
const BID = { seat: MIDDLEHAND, value: DECLARER_BID };
const SAID_BID = { ...BID, action: "bid" } as const;

function declaring(game: "herz" | "null", levels: { hand?: boolean; ouvert?: boolean } = {}): Declaring {
    return {
        ...declaringAt("declared"),
        declaration: { game, hand: levels.hand ?? false, ouvert: levels.ouvert ?? false, announcement: "none" },
    };
}

// A game in play: the middlehand declared at 18 after a bid; `changes` are what a case is about.
function gameInPlay(changes: Partial<Hand> = {}, game: Declaring = declaring("herz")): Table {
    const dealt = table(1, [10, 10, 10], { declaring: game, current: [] });
    return {
        ...dealt,
        hand: {
            ...(dealt.hand as Hand),
            auction: auctionWith({ declared: BID, words: [SAID_BID], steps: [SAID_BID] }),
            ...changes,
        },
    };
}

function withKontra(changes: Partial<Kontra>): Partial<Hand> {
    return { playing: playing({ kontra: kontraWith(changes) }) };
}

describe("summaryScene", () => {
    it("names the game with its levels and its suit's sign, and who plays it at which bid", () => {
        const summary = summaryScene(gameInPlay({}, declaring("herz", { hand: true })));

        expect(summary).toMatchObject({
            name: words["game.handName"]({ game: words["game.herz"] }),
            sign: "herz",
            declarer: { name: "player 2" },
            kontra: null,
            ramsch: null,
        });
        const { declarer } = summary ?? {};
        expect([declarer?.before, declarer?.name, declarer?.after].join("")).toBe(
            words["table.playsValue"]({ name: "player 2", value: String(DECLARER_BID) }),
        );
    });

    it("reads the level a refusal demands instead of the announcement", () => {
        const announced: Declaring = {
            ...declaring("herz"),
            declaration: { game: "herz", hand: true, ouvert: false, announcement: "schneider" },
        };

        expect(summaryScene(gameInPlay({}, announced))?.announcement).toBe(words["game.announcedSchneider"]);
        expect(summaryScene(gameInPlay({ playing: playing({ demanded: "schwarz" }) }, announced))?.announcement).toBe(
            words["result.demandedSchwarz"],
        );
    });

    it("gives Null no suit sign", () => {
        expect(summaryScene(gameInPlay({}, declaring("null")))?.sign).toBeNull();
    });

    it("says the last Kontra word with the factor", () => {
        const said = [{ seat: 1, word: "kontra" }] as Kontra["said"];

        expect(summaryScene(gameInPlay(withKontra({ said, factor: 2 })))?.kontra).toEqual(
            words["kontra.plaque"]({ word: wordLabel("kontra"), factor: "2" }),
        );
    });

    it("says whom the first card waits on", () => {
        const summary = summaryScene(gameInPlay(withKontra({ first_card_waits_on: [1] })));

        expect(summary?.firstCardWait).toContain("player 1");
    });

    it("carries the running points of the table", () => {
        const summary = summaryScene(
            gameInPlay({ playing: playing({ running_points: { declarer: 31, opponents: 12 } }) }),
        );

        expect(summary?.points?.points).toEqual({ declarer: 31, opponents: 12 });
    });

    it("says the Bock factor", () => {
        const bock: Bock = { factor: 2 } as Bock;

        expect(summaryScene({ ...gameInPlay(), bock })?.bock).toEqual(words["bock.plaque"]({ factor: "2" }));
    });

    it("says the hand waits for a sitter", () => {
        expect(summaryScene(gameInPlay({ waiting_seat: 1 }))?.waitsForSitter).toBe(words["table.waitingForPlayers"]);
    });

    it("gives a game declared in the stage its bid and no declarer line", () => {
        const stage = gameInPlay({ auction: auctionWith({ declared: BID }) });

        expect(summaryScene(stage)).toMatchObject({
            stageBid: words["table.bidValue"]({ value: String(DECLARER_BID) }),
            declarer: null,
        });
    });

    it("names a Ramsch with its pushes", () => {
        const dealt = table(1, [10, 10, 10], { declaring: null });
        const ramsch = { ...dealt, hand: { ...(dealt.hand as Hand), ramsch: true, pushes: 1, push_factor: 2 } };

        expect(summaryScene(ramsch)).toMatchObject({
            name: words["table.ramsch"],
            sign: null,
            declarer: null,
            ramsch: {
                pushes: words["table.pushCount"]({ count: 1 }),
                factor: words["table.pushFactor"]({ factor: "2" }),
            },
        });
    });

    it("has no summary before a game is declared", () => {
        expect(summaryScene(table(1, [10, 10, 10], { declaring: null }))).toBeNull();
    });
});
