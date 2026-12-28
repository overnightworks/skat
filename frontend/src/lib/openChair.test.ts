import { describe, expect, it } from "vitest";
import { cuesBetween } from "#lib/cues.ts";
import { handWaits, lockedChairs, noticeStanding, possessive, seatNotice, sitQuestionLine } from "#lib/openChair.ts";
import { words } from "#lib/words.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import { declarerStage, type Chair, type Hand, type Table } from "../routes/(start)/tables.ts";

const OPEN_SEAT = 3;

function chairOf(seat: number, name: string | null, kind: Chair["occupant_kind"], former: string | null = null): Chair {
    return {
        seat,
        occupant_name: name,
        occupant_kind: name === null ? null : kind,
        is_mine: false,
        is_away: false,
        ready: false,
        total: null,
        hand: { position: "forehand", card_count: 10 },
        former_holder_name: former,
        is_mine_to_return: false,
        nudge: null,
        turn_state: null,
        keep_days: null,
        continues: false,
    };
}

function handOf(waitingSeat: number | null): Hand {
    return {
        dealer_seat: 1,
        own_cards: [],
        from_skat: [],
        skat_count: 2,
        waiting_seat: waitingSeat,
        abort: null,
        abortable: waitingSeat !== null,
        ramsch: false,
        pushing: null,
        pushes: 0,
        push_factor: 1,
        auction: auctionWith(),
        declaring: null,
        playing: null,
    };
}

function tableOf(hand: Hand | null, ...chairs: Chair[]): Table {
    return {
        id: "a".repeat(32),
        version: 1,
        chairs,
        watchers: 0,
        reactions: [],
        offers: [],
        hand,
        result: null,
        passed_in: null,
        series: null,
        series_number: 1,
        aborted: null,
        options: null,
        style: null,
        bock: null,
        ended: null,
    };
}

const felix = { ...chairOf(1, "Felix", "person"), is_mine: true };
const anna = chairOf(2, "Anna", "person");
const novaThere = chairOf(OPEN_SEAT, "Nova", "agent");
const openAfterNova = chairOf(OPEN_SEAT, null, null, "Nova");

describe("a hand that waits", () => {
    it.each([
        ["a hand with an open seat", handOf(OPEN_SEAT), true],
        ["a hand with every chair taken", handOf(null), false],
        ["no hand", null, false],
        ["no table yet", undefined, false],
    ])("%s: waits is %s", (_case, hand, waits) => {
        expect(handWaits(hand)).toBe(waits);
    });
});

describe("the line under the question before a sit", () => {
    it.each([
        ["Nova", "Du übernimmst Novas Karten."],
        ["Anna", "Du übernimmst Annas Karten."],
        ["Felix", "Du übernimmst Felix’ Karten."],
        ["Hans", "Du übernimmst Hans’ Karten."],
        ["Max", "Du übernimmst Max’ Karten."],
        ["Franz", "Du übernimmst Franz’ Karten."],
        ["Fritz", "Du übernimmst Fritz’ Karten."],
        ["Strauß", "Du übernimmst Strauß’ Karten."],
        ["Alice", "Du übernimmst Alice’ Karten."],
        ["Alex", "Du übernimmst Alex’ Karten."],
        ["FELIX", "Du übernimmst FELIX’ Karten."],
        ["Carlos", "Du übernimmst Carlos’ Karten."],
        ["Lena", "Du übernimmst Lenas Karten."],
    ])("names %s: %s", (name, line) => {
        expect(sitQuestionLine(name)).toBe(line);
    });

    it("names no one for a chair freed before its holder was written down", () => {
        expect(sitQuestionLine(null)).toBe("Du übernimmst die Karten dieses Platzes.");
    });
});

describe("possessive", () => {
    it.each([
        ["Anna", "Annas"],
        ["Max", "Max’"],
        ["Felix", "Felix’"],
    ])("puts %s in the genitive: %s", (name, genitive) => {
        expect(possessive(name)).toBe(genitive);
    });
});

// The notice the page reads once when a streamed table follows `before`.
function noticeBetween(before: Table, after: Table): ReturnType<typeof seatNotice> {
    const next = { ...after, version: before.version + 1 };
    return seatNotice(cuesBetween(before, next), next);
}

describe("the notice to the others about a chair changing hands", () => {
    it("says an agent left when its chair opens in the running hand", () => {
        const before = tableOf(handOf(null), felix, anna, novaThere);
        const after = tableOf(handOf(OPEN_SEAT), felix, anna, openAfterNova);

        expect(noticeBetween(before, after)).toEqual({
            text: words["table.agentLeft"]({ name: "Nova" }),
            initials: [null],
            seat: OPEN_SEAT,
            occupied: false,
        });
    });

    it("says a person stood up when their chair opens in the running hand", () => {
        const before = tableOf(handOf(null), felix, anna, chairOf(OPEN_SEAT, "Lena", "person"));
        const after = tableOf(handOf(OPEN_SEAT), felix, anna, chairOf(OPEN_SEAT, null, null, "Lena"));

        expect(noticeBetween(before, after)).toEqual({
            text: words["table.standUpNotice"]({ name: "Lena" }),
            initials: ["L"],
            seat: OPEN_SEAT,
            occupied: false,
        });
    });

    it("tells a viewer who holds no chair of the hand that a person stood up but not that an agent left", () => {
        const watcher = { ...felix, is_mine: false };
        const lena = chairOf(OPEN_SEAT, "Lena", "person");
        const standing = noticeBetween(
            tableOf(handOf(null), watcher, anna, lena),
            tableOf(handOf(OPEN_SEAT), watcher, anna, chairOf(OPEN_SEAT, null, null, "Lena")),
        );

        expect(standing?.text).toBe(words["table.standUpNotice"]({ name: "Lena" }));
        expect(
            noticeBetween(
                tableOf(handOf(null), watcher, anna, novaThere),
                tableOf(handOf(OPEN_SEAT), watcher, anna, openAfterNova),
            ),
        ).toBeNull();
    });

    it("says nothing to the person who stood up herself", () => {
        const before = tableOf(handOf(null), felix, anna, { ...chairOf(OPEN_SEAT, "Lena", "person"), is_mine: true });
        const after = tableOf(handOf(OPEN_SEAT), felix, anna, chairOf(OPEN_SEAT, null, null, "Lena"));

        expect(noticeBetween(before, after)).toBeNull();
    });

    it("says nothing when a person stands up between hands", () => {
        const before = tableOf(null, felix, anna, chairOf(OPEN_SEAT, "Lena", "person"));
        const after = tableOf(null, felix, anna, chairOf(OPEN_SEAT, null, null));

        expect(noticeBetween(before, after)).toBeNull();
    });

    it("says nothing when an agent leaves between hands", () => {
        const before = tableOf(null, felix, anna, novaThere);
        const after = tableOf(null, felix, anna, chairOf(OPEN_SEAT, null, null));

        expect(noticeBetween(before, after)).toBeNull();
    });

    it("says nothing while the chair stays open", () => {
        const before = tableOf(handOf(OPEN_SEAT), felix, anna, openAfterNova);

        expect(noticeBetween(before, tableOf(handOf(OPEN_SEAT), felix, anna, openAfterNova))).toBeNull();
    });

    it.each([
        ["a person", chairOf(OPEN_SEAT, "Lena", "person"), "L"],
        ["an agent", chairOf(OPEN_SEAT, "Nova", "agent"), null],
    ])("says %s plays on when they take the open chair", (_who, taker, initial) => {
        const before = tableOf(handOf(OPEN_SEAT), felix, anna, openAfterNova);
        const after = tableOf(handOf(null), felix, anna, taker);

        expect(noticeBetween(before, after)).toEqual({
            text: words["table.playsOn"]({ name: taker.occupant_name as string }),
            initials: [initial],
            seat: OPEN_SEAT,
            occupied: true,
        });
    });

    it("says nothing to the person who took the open chair herself", () => {
        const before = tableOf(handOf(OPEN_SEAT), felix, anna, openAfterNova);
        const after = tableOf(handOf(null), felix, anna, { ...chairOf(OPEN_SEAT, "Lena", "person"), is_mine: true });

        expect(noticeBetween(before, after)).toBeNull();
    });

    it("names an agent who sits on a chair that was free between hands", () => {
        const before = tableOf(null, felix, anna, chairOf(OPEN_SEAT, null, null));
        const after = tableOf(null, felix, anna, novaThere);

        expect(noticeBetween(before, after)).toEqual({
            text: words["table.agentSits"]({ name: "Nova" }),
            initials: [null],
            seat: OPEN_SEAT,
            occupied: true,
        });
    });

    it("names the agent although a person sat on another chair in the same update", () => {
        const before = tableOf(null, chairOf(1, null, null), anna, chairOf(OPEN_SEAT, null, null));
        const after = tableOf(null, chairOf(1, "Lena", "person"), anna, novaThere);

        expect(noticeBetween(before, after)?.text).toBe(words["table.agentSits"]({ name: "Nova" }));
    });

    it("says nothing when a person sits on a chair that was free between hands", () => {
        const before = tableOf(null, felix, anna, chairOf(OPEN_SEAT, null, null));
        const after = tableOf(null, felix, anna, chairOf(OPEN_SEAT, "Lena", "person"));

        expect(noticeBetween(before, after)).toBeNull();
    });

    it("says nothing while an agent stays in its chair between hands", () => {
        const before = tableOf(null, felix, anna, novaThere);

        expect(noticeBetween(before, tableOf(null, felix, anna, novaThere))).toBeNull();
    });
});

describe("a notice that stands on a streamed table", () => {
    const left = { text: "Nova ist gegangen", initials: [null], seat: OPEN_SEAT, occupied: false };
    const sits = { text: "Nova setzt sich", initials: [null], seat: OPEN_SEAT, occupied: true };

    it.each([
        ["an open chair stays open", left, openAfterNova, left],
        ["an occupied chair stays occupied", sits, novaThere, sits],
        ["someone sits in the chair the notice says left", left, novaThere, null],
        ["the agent leaves the chair the notice says it sat in", sits, openAfterNova, null],
        ["the notice names no chair", { ...left, seat: null }, novaThere, { ...left, seat: null }],
        ["there is no notice", null, novaThere, null],
    ])("when %s", (_case, shown, chair, standing) => {
        expect(noticeStanding(shown, tableOf(handOf(null), felix, anna, chair))).toEqual(standing);
    });
});

describe("the declarer's step", () => {
    const declaring = (waitingSeat: number | null): Table => ({
        ...tableOf({
            ...handOf(waitingSeat),
            declaring: { declarer_seat: 1, stage: "choosing", declaration: null, open_cards: [] },
        }),
        chairs: [{ ...felix, is_mine: true }, anna],
    });

    it("is the stage the declarer must act on while every chair is taken", () => {
        expect(declarerStage(declaring(null))).toBe("choosing");
    });

    it("is none while the hand waits for a sitter", () => {
        expect(declarerStage(declaring(OPEN_SEAT))).toBeNull();
    });
});

describe("the open chairs a stood-up person may not take", () => {
    const own = { ...chairOf(OPEN_SEAT, null, null, "Felix"), is_mine_to_return: true };
    const other = chairOf(2, null, null, "Nova");

    it("are every open chair but the one to return to", () => {
        expect(lockedChairs(tableOf(handOf(2), felix, other, own))).toEqual(new Set([2]));
    });

    it("are none for a watcher who held no chair of the hand", () => {
        expect(lockedChairs(tableOf(handOf(2), felix, other, chairOf(OPEN_SEAT, null, null)))).toEqual(new Set());
    });

    it("are every open chair once the chair to return to is taken", () => {
        const taken = { ...chairOf(OPEN_SEAT, "Lena", "person"), is_mine_to_return: true };

        expect(lockedChairs(tableOf(handOf(2), felix, other, taken))).toEqual(new Set([2]));
    });
});
