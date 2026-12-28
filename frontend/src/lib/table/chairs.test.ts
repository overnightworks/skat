import { loadKitWords } from "overnightworks-design/words";
import { describe, expect, it } from "vitest";
import { declaringAt, FOREHAND, kontraWith, MIDDLEHAND, playing, REARHAND, table } from "#lib/cues.fixtures.ts";
import type { SeatRefusalLine } from "#lib/seatRefusal.ts";
import { auctionWith } from "#lib/table.fixtures.ts";
import type { AuctionWord, Chair, Hand, Options, Table } from "../../routes/(start)/tables.ts";
import { auctionOf } from "./auction.ts";
import { chairScenes, seatsOnTurn, viewerIsOnTurn } from "./chairs.ts";
import { sitQuestionLine } from "#lib/openChair.ts";
import { resolve } from "$app/paths";
import { REACTION_TOKENS } from "#lib/wire.ts";
import { language, words } from "#lib/words.ts";
import { seriesAt } from "#lib/series.fixtures.ts";
import { LOST_GAME, ramschResult, table as withResult } from "#lib/result.fixtures.ts";
import { NO_RESULT_INPUT } from "./result.ts";
import { NOTHING_SERIES_TALK } from "./seriesScene.ts";
import { pageScene, seatSentence, surfaceScene, told, type Said } from "./scene.ts";
import { gameRows } from "./request.ts";
import { NO_TRICK_INPUT } from "./trick.ts";

const kitWords = await loadKitWords(language);

// A hand in its auction with every card still held; `changes` are what a case is about.
function inHand(changes: Partial<Hand> = {}): Table {
    const dealt = table(1, [10, 10, 10], { declaring: null });
    return { ...dealt, hand: { ...(dealt.hand as Hand), ...changes } };
}

function withChair(source: Table, seat: number, changes: Partial<Chair>): Table {
    return {
        ...source,
        chairs: source.chairs.map((chair) => (chair.seat === seat ? { ...chair, ...changes } : chair)),
    };
}

const BETWEEN_HANDS: Table = {
    ...inHand(),
    hand: null,
    chairs: inHand().chairs.map((chair) => ({ ...chair, hand: null })),
};

const SAYS_NOTHING = { word: null, out: false, waits: false, gives: false };

const PHASES: readonly { phase: string; hand: Partial<Hand>; seats: readonly number[] }[] = [
    {
        phase: "the auction waits for a bid",
        hand: { auction: auctionWith({ turn_seat: MIDDLEHAND, facing_seat: FOREHAND, awaiting: "bid" }) },
        seats: [MIDDLEHAND],
    },
    {
        phase: "the auction waits for an answer",
        hand: { auction: auctionWith({ turn_seat: FOREHAND, facing_seat: MIDDLEHAND, awaiting: "answer" }) },
        seats: [FOREHAND],
    },
    { phase: "the auction is over and nothing follows yet", hand: {}, seats: [] },
    { phase: "the declarer picks up or declares", hand: { declaring: declaringAt("choosing") }, seats: [MIDDLEHAND] },
    {
        phase: "the game is declared and no card is asked for yet",
        hand: { declaring: declaringAt("declared") },
        seats: [],
    },
    {
        phase: "the play waits for a card",
        hand: { declaring: declaringAt("declared"), playing: playing({ turn_seat: REARHAND }) },
        seats: [REARHAND],
    },
    {
        phase: "a Ramsch waits for a push",
        hand: {
            ramsch: true,
            pushing: { turn_seat: MIDDLEHAND, stage: "choosing", moves: [], factor: 1, put_back_cards: [] },
        },
        seats: [MIDDLEHAND],
    },
    {
        phase: "a Ramsch is played",
        hand: { ramsch: true, playing: playing({ turn_seat: FOREHAND }) },
        seats: [FOREHAND],
    },
    {
        phase: "the hand waits for a sitter",
        hand: { waiting_seat: REARHAND, playing: playing({ turn_seat: REARHAND }) },
        seats: [],
    },
    {
        phase: "the first card waits for a word",
        hand: {
            declaring: declaringAt("declared"),
            playing: playing({
                turn_seat: FOREHAND,
                kontra: {
                    said: [],
                    factor: 1,
                    my_word: null,
                    my_word_answered: false,
                    first_card_waits_on: [REARHAND],
                    first_card_declined: [],
                },
            }),
        },
        seats: [REARHAND],
    },
];

describe("seatsOnTurn", () => {
    it.each(PHASES)("names $seats while $phase", ({ hand, seats }) => {
        expect(seatsOnTurn(inHand(hand))).toEqual(seats);
    });

    it("names nobody between hands", () => {
        expect(seatsOnTurn(BETWEEN_HANDS)).toEqual([]);
    });
});

describe("viewerIsOnTurn", () => {
    const turn = MIDDLEHAND;
    const awaiting = inHand({ auction: auctionWith({ turn_seat: turn, facing_seat: FOREHAND, awaiting: "bid" }) });
    const viewerAt = (seat: number): Table => {
        const seated = awaiting.chairs.map((chair) => ({ ...chair, is_mine: chair.seat === seat }));
        return { ...awaiting, chairs: seated };
    };

    it("holds while the table waits on the viewer's chair", () => {
        expect(viewerIsOnTurn(viewerAt(turn))).toBe(true);
    });

    it("does not hold while the table waits on another chair", () => {
        expect(viewerIsOnTurn(viewerAt((turn + 1) % 3))).toBe(false);
    });

    it("does not hold for a viewer without a chair", () => {
        expect(viewerIsOnTurn(viewerAt(-1))).toBe(false);
    });
});

describe("chairScenes", () => {
    it("tells a free chair, a person, an agent and the viewer apart between hands", () => {
        let seats = withChair(BETWEEN_HANDS, FOREHAND, { occupant_name: "Anna" });
        seats = withChair(seats, MIDDLEHAND, { occupant_name: "Karl", occupant_kind: "agent" });
        seats = withChair(seats, REARHAND, { occupant_name: null, occupant_kind: null });

        expect(chairScenes(seats, kitWords)).toEqual([
            {
                seat: FOREHAND,
                place: "left",
                sitter: { kind: "person", name: "Anna", away: false },
                who: "Anna",
                whoTyped: true,
                mine: false,
                hand: null,
                onTurn: false,
                role: null,
                ready: null,
                auction: SAYS_NOTHING,
                pushed: false,
                word: null,
                coaster: null,
                bell: null,
                grumble: null,
                marks: [],
                open: null,
                faceDown: null,
                held: false,
                free: null,
                name: "Anna",
                thinkingName: null,
            },
            {
                seat: MIDDLEHAND,
                place: "right",
                sitter: { kind: "agent", name: "Karl", away: false, keepDays: null, stopped: null, thinking: null },
                who: "Karl",
                whoTyped: true,
                mine: false,
                hand: null,
                onTurn: false,
                role: null,
                ready: null,
                auction: SAYS_NOTHING,
                pushed: false,
                word: null,
                coaster: null,
                bell: null,
                grumble: null,
                marks: [],
                open: null,
                faceDown: null,
                held: false,
                free: null,
                name: "Karl, KI",
                thinkingName: null,
            },
            {
                seat: REARHAND,
                place: "near",
                sitter: { kind: "free" },
                who: "Frei",
                whoTyped: false,
                mine: false,
                hand: null,
                onTurn: false,
                role: null,
                ready: null,
                auction: SAYS_NOTHING,
                pushed: false,
                word: null,
                coaster: null,
                bell: null,
                grumble: null,
                marks: [],
                open: null,
                faceDown: null,
                held: false,
                free: "take",
                name: "Freier Platz",
                thinkingName: null,
            },
        ]);
    });

    it.each([
        { name: "a total as it stands", total: 96, text: "96" },
        { name: "a newcomer's and a new series' nought", total: 0, text: "0" },
        { name: "a negative total with the minus sign", total: -24, text: "−24" },
    ])("carries a coaster with $name, named as the coaster with it", ({ total, text }) => {
        const [chair] = chairScenes(withChair(BETWEEN_HANDS, FOREHAND, { occupant_name: "Anna", total }), kitWords);

        expect(chair?.coaster).toEqual({ text, name: `${words["table.objectCoaster"]} ${text}` });
    });

    it("carries no coaster before the first result and at a free chair", () => {
        const seats = withChair(BETWEEN_HANDS, REARHAND, { occupant_name: null, occupant_kind: null });

        expect(chairScenes(seats, kitWords).map(({ coaster }) => coaster)).toEqual([null, null, null]);
    });

    it("names the bell after the sitter at the chair the page offers it at, and offers none at a free chair", () => {
        const seats = withChair(withChair(BETWEEN_HANDS, FOREHAND, { occupant_name: "Anna" }), MIDDLEHAND, {
            occupant_name: null,
            occupant_kind: null,
        });
        const nudging = { offeredAt: (seat: number) => seat !== REARHAND, grumblingAt: () => null };

        expect(chairScenes(seats, kitWords, { nudging }).map(({ bell }) => bell)).toEqual([
            `Anna ${words["table.nudge"]}`,
            null,
            null,
        ]);
    });

    it("carries the line a chair grumbles while its cowbell rings, and none at the others", () => {
        const nudging = {
            offeredAt: () => false,
            grumblingAt: (seat: number) => (seat === MIDDLEHAND ? "Hetz mich nicht!" : null),
        };

        expect(chairScenes(BETWEEN_HANDS, kitWords, { nudging }).map(({ grumble }) => grumble)).toEqual([
            null,
            "Hetz mich nicht!",
            null,
        ]);
    });

    it("stands the later of two words a seat said at its chair", () => {
        const kontra = kontraWith({
            said: [
                { seat: FOREHAND, word: "kontra" },
                { seat: MIDDLEHAND, word: "re" },
                { seat: FOREHAND, word: "supra" },
            ],
            factor: 8,
        });

        const [first, second, third] = chairScenes(table(1, [10, 10, 10], { kontra }), kitWords).toSorted(
            (left, right) => left.seat - right.seat,
        );

        expect([first?.word?.kind, second?.word?.kind, third?.word]).toEqual(["supra", "re", null]);
    });

    it.each([
        { case: "30 days", days: 30, name: `Karl, KI, ${kitWords["aiMark.keeps"](30)}` },
        { case: "a single day", days: 1, name: `Karl, KI, ${kitWords["aiMark.keeps"](1)}` },
        { case: "no period", days: null, name: "Karl, KI" },
    ])("tells an agent's keep period in its sitter and its name: $case", ({ days, name }) => {
        const seats = withChair(BETWEEN_HANDS, MIDDLEHAND, {
            occupant_name: "Karl",
            occupant_kind: "agent",
            keep_days: days,
        });

        const chair = chairScenes(seats, kitWords).find((each) => each.seat === MIDDLEHAND);

        expect(chair).toMatchObject({ sitter: { kind: "agent", keepDays: days }, name });
    });

    it.each([
        {
            case: "a stopped outcome",
            stated: { stopped: "budget_spent", thinking_seconds_left: null },
            sitter: { stopped: "budget_spent", thinking: null },
            thinkingName: null,
        },
        {
            case: "a running turn",
            stated: { stopped: null, thinking_seconds_left: 87 },
            sitter: { stopped: null, thinking: { thinking_seconds_left: 87 } },
            thinkingName: "Karl, KI, denkt",
        },
        { case: "nothing", stated: null, sitter: { stopped: null, thinking: null }, thinkingName: null },
    ] as const)(
        "tells what an agent's runner stated in its sitter, and its thinking in a name of its own: $case",
        ({ stated, sitter, thinkingName }) => {
            const seats = withChair(BETWEEN_HANDS, MIDDLEHAND, {
                occupant_name: "Karl",
                occupant_kind: "agent",
                turn_state: stated,
            });

            const chair = chairScenes(seats, kitWords).find((each) => each.seat === MIDDLEHAND);

            expect(chair).toMatchObject({ sitter, name: "Karl, KI", thinkingName });
        },
    );

    it("hands on the statement of a running turn itself, however often the chairs are drawn from one answer", () => {
        const stated = { stopped: null, thinking_seconds_left: 120 };
        const seats = withChair(BETWEEN_HANDS, MIDDLEHAND, {
            occupant_name: "Karl",
            occupant_kind: "agent",
            turn_state: stated,
        });

        const thinking = [chairScenes(seats, kitWords), chairScenes(seats, kitWords)].map((chairs) => {
            const sitter = chairs.find((each) => each.seat === MIDDLEHAND)?.sitter;
            return sitter?.kind === "agent" ? sitter.thinking : undefined;
        });

        expect(thinking[0]).toBe(stated);
        expect(thinking[1]).toBe(stated);
    });

    it("tells that a chair pushed the skat on, at every viewer's page and in the chair's name", () => {
        const pushing: Hand["pushing"] = {
            turn_seat: REARHAND,
            stage: "choosing",
            moves: [{ seat: MIDDLEHAND, action: "pushed" }],
            factor: 2,
            put_back_cards: [],
        };
        const pushed = inHand({ ramsch: true, declaring: null, pushing });

        const [first, second] = chairScenes(pushed, kitWords).toSorted((left, right) => left.seat - right.seat);

        expect(first?.pushed).toBe(false);
        expect(second).toMatchObject({ pushed: true });
        expect(second?.name).toContain(words["table.push"]);
    });

    it("shows the first card's cross at the chair that said no, in its name before the turn, while another still owes the word", () => {
        const waiting = table(1, [10, 10, 10], {
            kontra: kontraWith({ first_card_waits_on: [REARHAND], first_card_declined: [FOREHAND] }),
        });

        const [declined, , owing] = chairScenes(waiting, kitWords).toSorted((left, right) => left.seat - right.seat);

        expect(declined).toMatchObject({
            marks: ["declined"],
            name: `player 1, Vorhand, ${words["table.defends"]}, 10 Karten, ${words["table.saidNo"]}`,
        });
        expect(owing).toMatchObject({ marks: [], onTurn: true });
    });

    it("leaves no chair on turn while a finished trick rests or glides", () => {
        const running = table(1, [10, 9, 1], { current: [] });

        expect(chairScenes(running, kitWords, { trickMoving: true }).some(({ onTurn }) => onTurn)).toBe(false);
        expect(chairScenes(running, kitWords).some(({ onTurn }) => onTurn)).toBe(true);
    });

    it("tells each chair's position, the dealer, the cards left and the turn in a hand", () => {
        const running = table(1, [10, 9, 1], { current: [] });

        expect(chairScenes(running, kitWords).map(({ hand, onTurn, name }) => ({ hand, onTurn, name }))).toEqual([
            {
                hand: { position: "forehand", dealer: false, cardsLeft: 10 },
                onTurn: true,
                name: "player 1, Vorhand, Gegenspiel, 10 Karten, am Zug",
            },
            {
                hand: { position: "middlehand", dealer: false, cardsLeft: 9 },
                onTurn: false,
                name: "player 2, Mittelhand, spielt, 9 Karten",
            },
            {
                hand: { position: "rearhand", dealer: true, cardsLeft: 1 },
                onTurn: false,
                name: "player 3, Hinterhand, Geber, Gegenspiel, 1 Karte",
            },
        ]);
    });

    it("names the viewer's own chair „Du“ and says who is away", () => {
        let seats = withChair(inHand(), FOREHAND, { is_mine: true });
        seats = withChair(seats, MIDDLEHAND, { is_away: true });

        const [away, , own] = chairScenes(seats, kitWords);

        expect(own).toMatchObject({ who: "Du", whoTyped: false, mine: true, name: "Du, Vorhand, 10 Karten" });
        expect(away).toMatchObject({
            sitter: { kind: "person", name: "player 2", away: true },
            name: "player 2, nicht da, Mittelhand, 10 Karten",
        });
    });

    it("tells a chair freed in a running hand by the position, the dealer and the cards left there", () => {
        const waiting = withChair(inHand({ waiting_seat: REARHAND }), REARHAND, {
            occupant_name: null,
            occupant_kind: null,
        });

        const freed = chairScenes(waiting, kitWords).find((chair) => chair.seat === REARHAND);

        expect(freed).toMatchObject({
            sitter: { kind: "free" },
            who: "Frei",
            hand: { position: "rearhand", dealer: true, cardsLeft: 10 },
            name: "Freier Platz, Hinterhand, Geber, 10 Karten",
        });
    });

    it("holds the cards a chair lays open to every viewer and none for a chair that lays none", () => {
        const cards = [{ suit: "herz", rank: "ten" } as const];
        const open = table(6, [8, 8, 8], { current: [], openHands: [{ seat: FOREHAND, cards }] });

        const opens = chairScenes(open, kitWords).map((chair) => [chair.seat, chair.open]);

        expect(opens).toEqual(
            expect.arrayContaining([
                [FOREHAND, cards],
                [MIDDLEHAND, null],
            ]),
        );
    });

    it.each([
        { counts: "as many as another chair has left hidden", seat: MIDDLEHAND, expected: 7 },
        { counts: "none for a chair whose cards lie open", seat: FOREHAND, expected: null },
        { counts: "none for the viewer's own chair", seat: REARHAND, expected: null },
    ])("tells the cards a chair holds face down: $counts", ({ seat, expected }) => {
        const cards = [{ suit: "herz", rank: "ten" } as const];
        const open = table(6, [8, 7, 8], { current: [], openHands: [{ seat: FOREHAND, cards }] });

        const chair = chairScenes(withChair(open, REARHAND, { is_mine: true }), kitWords).find(
            (each) => each.seat === seat,
        );

        expect(chair?.faceDown).toBe(expected);
    });

    it("tells no cards held face down between hands", () => {
        expect(chairScenes(BETWEEN_HANDS, kitWords).map((chair) => chair.faceDown)).toEqual([null, null, null]);
    });

    it("tells the word of a chair freed after it bid without a name", () => {
        const bid: AuctionWord = { seat: REARHAND, action: "bid", value: 18 };
        const freed = withChair(
            inHand({
                auction: auctionWith({ awaiting: "bid", turn_seat: FOREHAND, facing_seat: MIDDLEHAND, steps: [bid] }),
            }),
            REARHAND,
            { occupant_name: null, occupant_kind: null },
        );

        const scene = chairScenes(freed, kitWords).find((chair) => chair.seat === REARHAND);

        expect(scene?.name).toContain(words["table.chairSays"]({ name: words["table.seatFree"], word: "18" }));
    });

    it("stands the viewer's own chair near and the two others left and right in playing order", () => {
        const seats = withChair(inHand(), MIDDLEHAND, { is_mine: true });

        expect(chairScenes(seats, kitWords).map(({ seat, place }) => ({ seat, place }))).toEqual([
            { seat: REARHAND, place: "left" },
            { seat: FOREHAND, place: "right" },
            { seat: MIDDLEHAND, place: "near" },
        ]);
    });

    it.each([
        { who: "the sitter who tapped", seat: 1, mark: words["table.readyMark"], ready: true },
        { who: "a sitter who has not tapped yet", seat: 2, mark: words["table.notReadyMark"], ready: false },
    ])("tells $who in the chair's name while the result stands", ({ seat, mark, ready }) => {
        const chair = chairScenes(withResult(3, {}, { 1: { ready: true } }), kitWords).find(
            (each) => each.seat === seat,
        );

        expect(chair).toMatchObject({ ready });
        expect(chair?.name).toContain(mark);
    });

    it.each([
        { case: "the declarer decides", source: inHand({ declaring: declaringAt("choosing") }) },
        {
            case: "the game is played",
            source: inHand({ declaring: declaringAt("declared"), playing: playing({ turn_seat: REARHAND }) }),
        },
        { case: "the result stands", source: withResult(3, {}) },
    ])("names the declarer's chair „spielt“ and the two others „Gegenspiel“ while $case", ({ source }) => {
        const scenes = chairScenes(source, kitWords);

        expect(scenes.map(({ seat, role }) => [seat, role])).toEqual(
            expect.arrayContaining([
                [FOREHAND, "defender"],
                [MIDDLEHAND, "declarer"],
                [REARHAND, "defender"],
            ]),
        );
        expect(scenes.find((chair) => chair.role === "declarer")?.name).toContain(words["table.plays"]);
        expect(scenes.find((chair) => chair.seat === FOREHAND)?.name).toContain(words["table.defends"]);
    });

    it.each([
        { case: "a Ramsch is played", source: inHand({ ramsch: true, declaring: null, playing: playing({}) }) },
        {
            case: "a Ramsch's result stands",
            source: { ...withResult(3, null), result: ramschResult([20, 14, 86], [0, 0, -344], {}) },
        },
        { case: "the auction runs", source: inHand({ declaring: null }) },
        { case: "a hand is passed in", source: { ...BETWEEN_HANDS, passed_in: { next_dealer_seat: MIDDLEHAND } } },
        { case: "no hand runs", source: BETWEEN_HANDS },
    ])("names no role while $case", ({ source }) => {
        expect(chairScenes(source, kitWords).map(({ role }) => role)).toEqual([null, null, null]);
    });

    it("tells no tap of a free chair and none while no result stands", () => {
        const free = chairScenes(withResult(3, {}, { 2: { occupant_name: null, occupant_kind: null } }), kitWords);

        expect(free.find((each) => each.seat === 2)).toMatchObject({ ready: null });
        expect(chairScenes(withResult(3, null), kitWords).map((each) => each.ready)).toEqual([null, null, null]);
    });

    it("tells no tap while the series' end takes the result's place", () => {
        const proposal = { proposer_seat: 2, agreed_seats: [2], answer_by: "2026-11-19T12:01:00Z" };
        const asking = { ...withResult(3, {}), series: seriesAt({ end_proposal: proposal }) };

        expect(chairScenes(asking, kitWords).map((each) => each.ready)).toEqual([null, null, null]);
    });

    it("tells the taps again once the proposal is refused, as the result card returns", () => {
        const refused = { ...withResult(3, {}, { 1: { ready: true } }), series: seriesAt({ end_refused_seats: [2] }) };

        const taps = new Map(chairScenes(refused, kitWords).map((each) => [each.seat, each.ready]));

        expect([taps.get(1), taps.get(2)]).toEqual([true, false]);
    });
});

describe("surfaceScene", () => {
    const SAID: Said = {
        notice: null,
        taken: null,
        refusal: null,
        note: "",
        asking: null,
        waiting: 0,
        planTakenBack: "",
    };

    it("names the table for its landmark and carries the chairs, the taps and the seat sentence", () => {
        const scene = surfaceScene(BETWEEN_HANDS, kitWords, { lamp: 2 }, { ...SAID, notice: "Anna ist aufgestanden" });

        expect(scene).toEqual({
            page: null,
            status: null,
            framed: false,
            name: "Skattisch",
            chairs: chairScenes(BETWEEN_HANDS, kitWords),
            seeThrough: new Set(),
            taps: { lamp: 2 },
            watchers: BETWEEN_HANDS.watchers,
            seated: false,
            handRuns: false,
            question: null,
            notice: "Anna ist aufgestanden",
            taken: null,
            refusal: null,
            note: null,
            hand: null,
            skat: null,
            deal: null,
            cardUnderWay: false,
            follow: null,
            summary: null,
            trick: null,
            lastTrick: { name: words["play.lastTrick"], key: words["play.lastTrickKey"], trick: null, shown: false },
            result: null,
            motion: undefined,
            lobby: expect.anything() as unknown,
            rules: expect.any(Array) as unknown,
            auction: auctionOf(BETWEEN_HANDS),
            declaringPlaque: null,
            planTakenBack: null,
            request: null,
            game: gameRows(BETWEEN_HANDS, null),
            agents: {
                tableId: BETWEEN_HANDS.id,
                streamedVersion: null,
                seatedAgents: "",
                watchers: BETWEEN_HANDS.watchers,
                shown: false,
                stopped: {},
            },
            declaring: null,
            series: null,
            seriesEnd: null,
            pushing: null,
            reactions: { tray: expect.any(Array) as unknown, thrown: [], sentence: null },
        });
    });

    it("carries the call the page lies framed in and the chairs that show its video through", () => {
        const call = { framed: true, seeThrough: new Set([2]) };

        const scene = surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, { call });

        expect([scene.framed, scene.seeThrough]).toEqual([true, call.seeThrough]);
    });

    it("hands what the page holds of the nudge on to its chairs", () => {
        const nudging = { offeredAt: () => false, grumblingAt: () => "Hetz mich nicht!" };

        const scene = surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, { nudging });

        expect(scene.chairs).toEqual(chairScenes(BETWEEN_HANDS, kitWords, { nudging }));
        expect(scene.chairs[0]?.grumble).toBe("Hetz mich nicht!");
    });

    it("carries a tray key for every emote of the wire, each named by a word of its own", () => {
        const { tray } = surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID).reactions;
        const named = tray.map(({ word }) => word);

        expect(tray.map(({ emote }) => emote)).toEqual(REACTION_TOKENS);
        expect(named).not.toContain("");
        expect(new Set(named).size).toBe(REACTION_TOKENS.length);
    });

    it("carries what the page's stream brought of the agents, with the table's id and its watchers", () => {
        const agents = { streamedVersion: 7, seatedAgents: "Nova", shown: true };

        const scene = surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, { agents });

        expect(scene.agents).toEqual({
            ...agents,
            tableId: BETWEEN_HANDS.id,
            watchers: BETWEEN_HANDS.watchers,
            stopped: {},
        });
    });

    it("carries the stopped outcome of each seated agent that states one, by its name", () => {
        const seats = withChair(
            withChair(BETWEEN_HANDS, MIDDLEHAND, {
                occupant_name: "Karl",
                occupant_kind: "agent",
                turn_state: { stopped: "budget_spent", thinking_seconds_left: null },
            }),
            FOREHAND,
            { occupant_name: "Nova", occupant_kind: "agent", turn_state: null },
        );

        expect(surfaceScene(seats, kitWords, {}, SAID).agents.stopped).toEqual({ Karl: "budget_spent" });
    });

    it("lays the deck at the dealer's side and holds the viewer's bid bar while the page deals, and neither else", () => {
        const sitting = withChair(inHand(), FOREHAND, { is_mine: true });
        const dealerPlace = chairScenes(sitting, kitWords).find((chair) => chair.hand?.dealer)?.place;

        const dealing = surfaceScene(sitting, kitWords, {}, SAID, { dealing: { step: 0 } });
        const dealt = surfaceScene(sitting, kitWords, {}, SAID);

        expect(dealerPlace).toBeDefined();
        expect(dealing.deal?.side).toBe(dealerPlace);
        expect(dealing.auction).toEqual(auctionOf(sitting, true));
        expect(dealt.deal).toBeNull();
        expect(dealt.auction).toEqual(auctionOf(sitting));
        expect(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, { dealing: { step: 0 } }).deal).toBeNull();
    });

    it("carries the motion set in force through to the scene, none while no motion is in force", () => {
        const moving = surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, {
            trick: { ...NO_TRICK_INPUT, motion: "verspielt" },
        });

        expect(moving.motion).toBe("verspielt");
        expect(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID).motion).toBeUndefined();
    });

    it("names the lobby key and marks it with the count of the tables that wait and says where it leads", () => {
        const scene = surfaceScene(BETWEEN_HANDS, kitWords, {}, { ...SAID, waiting: 3 });

        expect(scene.lobby).toEqual({ name: words["table.lobbyWaiting"](3), href: resolve("/(start)"), mark: "3" });
    });

    it("lists the rows of the table's rules, the official one for a table without house rules, none for unknown rules", () => {
        const official: Options = {
            show_running_points: false,
            kontra: null,
            bock: null,
            ramsch: null,
            give_up: { partner_agrees: false, any_time: false, refusing_costs_schneider: false },
        };
        const withPoints = { ...BETWEEN_HANDS, options: { ...official, show_running_points: true } };

        expect(
            surfaceScene({ ...BETWEEN_HANDS, options: official }, kitWords, {}, SAID).rules.map((row) => row.id),
        ).toEqual(["official"]);
        expect(surfaceScene(withPoints, kitWords, {}, SAID).rules.map((row) => row.id)).toEqual(["points"]);
        expect(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID).rules).toEqual([]);
    });

    it("tells a watcher from a sitter and a running hand from none", () => {
        const sitting = withChair(inHand(), FOREHAND, { is_mine: true });

        expect(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID)).toMatchObject({ seated: false, handRuns: false });
        expect(surfaceScene(sitting, kitWords, {}, SAID)).toMatchObject({ seated: true, handRuns: true });
    });

    it("asks about the open chair a tap named while the hand waits, naming whose cards the sitter takes over", () => {
        const open = withChair(inHand({ waiting_seat: 2 }), 2, { occupant_name: null, former_holder_name: "Nova" });

        const scene = surfaceScene(open, kitWords, {}, { ...SAID, asking: 2 });

        expect(scene.question).toEqual({ seat: 2, line: sitQuestionLine("Nova") });
    });

    it.each([
        { case: "no chair was tapped", asking: null, hand: inHand({ waiting_seat: 2 }) },
        { case: "the tapped chair was taken meanwhile", asking: 1, hand: inHand({ waiting_seat: 2 }) },
        {
            case: "the hand no longer waits",
            asking: 2,
            hand: withChair(inHand(), 2, { occupant_name: null }),
        },
    ])("asks nothing when $case", ({ asking, hand }) => {
        expect(surfaceScene(hand, kitWords, {}, { ...SAID, asking }).question).toBeNull();
    });

    it("carries the sentence of a refused chair and says it aloud as plain text", () => {
        const refusal: SeatRefusalLine = {
            parts: ["Agent ", { marker: "switch", text: "dabei" }],
            text: "Agent dabei",
            choiceUrl: null,
        };

        const refused = surfaceScene(BETWEEN_HANDS, kitWords, {}, { ...SAID, refusal });

        expect([refused.refusal, told(refused)]).toEqual([refusal, "Agent dabei"]);
    });

    it("says who got the chair and what could not be sent as sentences, and the first of the notices aloud", () => {
        const taken = surfaceScene(
            BETWEEN_HANDS,
            kitWords,
            {},
            { ...SAID, notice: "Anna sitzt", taken: "Cleo", note: "Nein" },
        );
        const failed = surfaceScene(BETWEEN_HANDS, kitWords, {}, { ...SAID, notice: "Anna sitzt", note: "Nein" });
        const seated = surfaceScene(BETWEEN_HANDS, kitWords, {}, { ...SAID, notice: "Anna sitzt" });

        expect(taken.taken).toBe(`${words["table.seatTaken"]} Cleo`);
        expect(told(taken)).toBe(taken.taken);
        expect(told(failed)).toBe("Nein");
        expect(told(seated)).toBe("Anna sitzt");
        expect(told(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID))).toBeNull();
    });

    it("says who threw what last, after what the table says of itself", () => {
        const reactions = { thrown: [], sentence: "Anna Feuer" };

        expect(told(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, { reactions }))).toBe("Anna Feuer");
        expect(told(surfaceScene(BETWEEN_HANDS, kitWords, {}, { ...SAID, notice: "Anna sitzt" }, { reactions }))).toBe(
            "Anna sitzt. Anna Feuer",
        );
    });

    it("carries the status of a lost line and never says it aloud", () => {
        const lost = surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID, { status: words["table.reconnecting"] });

        expect([lost.status, told(lost)]).toEqual([words["table.reconnecting"], null]);
    });

    it("tells a plan taken back after what could not be sent and before who left or sat", () => {
        const withNotice = { ...SAID, notice: "Anna sitzt", planTakenBack: "Dein Limit ist weg" };

        const back = surfaceScene(BETWEEN_HANDS, kitWords, {}, withNotice);
        const failed = surfaceScene(BETWEEN_HANDS, kitWords, {}, { ...withNotice, note: "Nein" });

        expect(back.planTakenBack).toBe("Dein Limit ist weg");
        expect(told(back)).toBe("Dein Limit ist weg");
        expect(told(failed)).toBe("Nein");
        expect(surfaceScene(BETWEEN_HANDS, kitWords, {}, SAID).planTakenBack).toBeNull();
    });

    it("says the result's sentence while it stands and no sentence of the chairs, once", () => {
        const input = { ...NO_RESULT_INPUT, counted: 3, said: 3 };
        const appeared = surfaceScene(withResult(3, LOST_GAME), kitWords, {}, SAID, { result: input });
        const later = surfaceScene(withResult(3, LOST_GAME), kitWords, {}, SAID, { result: { ...input, said: null } });

        expect(told(appeared)).toBe(appeared.result?.sentence);
        expect(told(later)).toBeNull();
    });

    it("says both the result's sentence and the chairs' sentence, the chairs' picked by their order", () => {
        const input = { ...NO_RESULT_INPUT, counted: 3, said: 3 };
        const both = surfaceScene(
            withResult(3, {}),
            kitWords,
            {},
            { ...SAID, notice: "Anna sitzt", note: "Nein" },
            { result: input },
        );

        expect(told(both)).toBe(`${both.result?.sentence ?? ""}. Nein`);
        expect(seatSentence(both)).toBe("Nein");
    });
});

describe("pageScene", () => {
    it("holds the lobby key and the state, and says aloud only the state's sentence", () => {
        const scene = pageScene({ kind: "missing", heading: words["closed.notFound"] }, null, 2);

        expect(scene).toMatchObject({
            name: "Skattisch",
            page: { kind: "missing" },
            status: null,
            lobby: { name: words["table.lobbyWaiting"](2), mark: "2" },
        });
        expect(told(scene)).toBe(words["closed.notFound"]);
    });

    it("holds the ended table's games for a closed page alone", () => {
        const closed = { kind: "closed", tableId: "t", heading: "Serie beendet", sub: "", rows: [] } as const;

        const scenes = [closed, { kind: "loading" } as const].map(
            (page) => pageScene(page, null, 0, NOTHING_SERIES_TALK).games,
        );

        expect([scenes[0]?.name, scenes[1]]).toEqual([words["table.seriesList"], null]);
    });

    it("says nothing while the page loads", () => {
        expect(told(pageScene({ kind: "loading" }, null, 0))).toBeNull();
    });

    it("carries a lost line's status without saying it", () => {
        const scene = pageScene({ kind: "loading" }, words["table.reconnecting"], 0);

        expect([scene.status, told(scene)]).toEqual([words["table.reconnecting"], null]);
    });
});
