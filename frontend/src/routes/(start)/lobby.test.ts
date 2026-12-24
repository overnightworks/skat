import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LOBBY_EVENTS_PATH } from "#lib/wire.ts";
import {
    cardOf,
    daysLeftWords,
    minutesLeft,
    openCardOf,
    sceneOf,
    titleOf,
    watchLobby,
    type LobbyChair,
    type LobbyTable,
    type OpenChair,
    type OpenTable,
} from "./lobby.ts";
import { OFFICIAL } from "./openingRules.ts";

const NOW = Date.UTC(2026, 10, 12, 12);
const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const SECOND = 1_000;

function chairOf(seat: number, overrides: Partial<LobbyChair> = {}): LobbyChair {
    return {
        seat,
        occupant_name: ["Anna", "Ben", "Felix"][seat] ?? null,
        occupant_kind: "person",
        is_mine: false,
        ready: false,
        total: null,
        is_away: false,
        is_turn: false,
        hold_seconds_left: null,
        turn_state: null,
        ...overrides,
    };
}

function tableOf(overrides: Partial<LobbyTable> = {}): LobbyTable {
    return {
        id: "a".repeat(32),
        private: false,
        title_name: "Ben",
        game_number: 9,
        game_count: 36,
        dealt: true,
        awaits_you: false,
        waits_on: null,
        result_waits: false,
        series_over: false,
        ends_at: null,
        chairs: [chairOf(0), chairOf(1), chairOf(2, { is_mine: true })],
        ...overrides,
    };
}

function openChairOf(seat: number, overrides: Partial<OpenChair> = {}): OpenChair {
    return {
        seat,
        occupant_name: ["Anna", "Ben", null][seat] ?? null,
        occupant_kind: seat < 2 ? "person" : null,
        is_away: false,
        hold_seconds_left: null,
        turn_state: null,
        ...overrides,
    };
}

function openTableOf(overrides: Partial<OpenTable> = {}): OpenTable {
    return {
        id: "c".repeat(32),
        title_name: "Tom",
        game_number: 0,
        game_count: 36,
        options: OFFICIAL,
        watchers: 2,
        free_chairs: 1,
        dealt: false,
        waiting_seat: null,
        ends_at: null,
        chairs: [openChairOf(0), openChairOf(1), openChairOf(2)],
        ...overrides,
    };
}

function ownChairOf(table: LobbyTable): LobbyChair {
    const own = table.chairs.find((chair) => chair.is_mine);
    if (own === undefined) throw new Error("the table has no own chair");
    return own;
}

describe("titleOf", () => {
    it.each([
        ["Ben", "Bens Tisch"],
        ["Max", "Max' Tisch"],
        ["Strauß", "Strauß' Tisch"],
        ["Lars", "Lars' Tisch"],
        ["Lenz", "Lenz' Tisch"],
        ["LARS", "LARS' Tisch"],
        [null, "Tisch"],
    ])("reads %s as %s", (name, title) => {
        expect(titleOf(name)).toBe(title);
    });
});

describe("daysLeftWords", () => {
    it.each([
        [12 * DAY + HOUR, "endet in 12 Tagen"],
        [DAY, "endet in 1 Tag"],
        [2 * DAY - SECOND, "endet in 1 Tag"],
        [DAY - SECOND, "endet heute"],
        [0, "endet heute"],
        [-3 * DAY, "endet heute"],
    ])("reads an end %i ms away as %s", (away, text) => {
        expect(daysLeftWords(new Date(NOW + away).toISOString(), NOW)).toBe(text);
    });
});

describe("minutesLeft", () => {
    it.each([
        [240, 0, 4],
        [240, 10 * SECOND, 4],
        [240, 60 * SECOND, 3],
        [300, 0, 5],
        [61, 0, 2],
        [60, 0, 1],
        [3, 0, 1],
        [240, 239 * SECOND, 1],
    ])("counts %i seconds after %i ms as %i whole minutes, rounded up", (seconds, held, minutes) => {
        expect(minutesLeft(seconds, held)).toBe(minutes);
    });

    it("has nothing left once the hold has run out", () => {
        expect(minutesLeft(240, 240 * SECOND)).toBeNull();
        expect(minutesLeft(240, 300 * SECOND)).toBeNull();
    });
});

describe("cardOf", () => {
    it("titles the card with the opener's name and opens the table", () => {
        const card = cardOf(tableOf({ id: "b".repeat(32) }), NOW, 0);

        expect(card.title).toBe("Bens Tisch");
        expect(card.openLabel).toBe("Bens Tisch öffnen");
        expect(card.id).toBe("b".repeat(32));
    });

    it.each([
        [{ game_number: 9, game_count: 36 }, "Spiel 9 von 36"],
        [{ game_number: 0, game_count: 36 }, "36 Spiele"],
        [{ game_number: 0, game_count: 1 }, "1 Spiel"],
        [{ game_number: null, game_count: null }, null],
    ])("reads the series of %o as %s", (series, progress) => {
        expect(cardOf(tableOf(series), NOW, 0).progress).toBe(progress);
    });

    it("marks a private table", () => {
        expect(cardOf(tableOf({ private: true }), NOW, 0).private).toBe(true);
        expect(cardOf(tableOf(), NOW, 0).private).toBe(false);
    });

    it("lists the chairs in the order the stream sends them, naming the own one Du", () => {
        const card = cardOf(tableOf(), NOW, 0);

        expect(card.seats.map((seat) => seat.name)).toEqual(["Anna", "Ben", "Du"]);
    });

    it("draws a free chair as the idle plate Frei with no total", () => {
        const free = chairOf(1, { occupant_name: null, occupant_kind: null, total: null });
        const card = cardOf(tableOf({ chairs: [chairOf(0), free, chairOf(2, { is_mine: true })] }), NOW, 0);

        expect(card.seats[1]).toMatchObject({ free: true, name: "Frei", total: null });
    });

    it("draws the running totals with a true minus sign", () => {
        const chairs = [
            chairOf(0, { total: 142 }),
            chairOf(1, { total: -30 }),
            chairOf(2, { is_mine: true, total: 0 }),
        ];

        expect(cardOf(tableOf({ chairs }), NOW, 0).seats.map((seat) => seat.total)).toEqual(["142", "−30", "0"]);
    });

    it("marks the chair whose move the hand waits for and nobody else", () => {
        const chairs = [chairOf(0), chairOf(1, { is_turn: true }), chairOf(2, { is_mine: true })];

        expect(cardOf(tableOf({ chairs }), NOW, 0).seats.map((seat) => seat.turn)).toEqual([false, true, false]);
    });

    it("draws an agent's chair as an agent", () => {
        const chairs = [chairOf(0, { occupant_kind: "agent" }), chairOf(1), chairOf(2, { is_mine: true })];

        expect(cardOf(tableOf({ chairs }), NOW, 0).seats.map((seat) => seat.agent)).toEqual([true, false, false]);
    });

    it.each([
        [
            "carries the stopped outcome the chair states",
            { stopped: "budget_spent", thinking_seconds_left: null },
            "budget_spent",
        ],
        ["carries none when only thinking is stated", { stopped: null, thinking_seconds_left: 30 }, null],
        ["carries none when nothing is stated", undefined, null],
    ] as const)("%s for its agent", (_name, turnState, expected) => {
        const chairs = [chairOf(0, { occupant_kind: "agent", ...(turnState ? { turn_state: turnState } : {}) })];

        expect(cardOf(tableOf({ chairs }), NOW, 0).seats[0]?.stopped).toBe(expected);
    });

    describe("away marks", () => {
        it("marks every chair the stream marks away", () => {
            const chairs = [chairOf(0, { is_away: true }), chairOf(1), chairOf(2, { is_mine: true })];

            expect(cardOf(tableOf({ chairs }), NOW, 0).seats.map((seat) => seat.away)).toEqual([true, false, false]);
        });

        it("marks the own chair when its hold runs", () => {
            const table = tableOf();
            ownChairOf(table).hold_seconds_left = 240;

            expect(cardOf(table, NOW, 0).seats[2]?.away).toBe(true);
        });

        it("marks the own chair when nobody is there and the table has its end", () => {
            const table = tableOf({ ends_at: new Date(NOW + 41 * DAY).toISOString() });

            expect(cardOf(table, NOW, 0).seats[2]?.away).toBe(true);
        });

        it("leaves the own chair unmarked where somebody is there", () => {
            expect(cardOf(tableOf(), NOW, 0).seats[2]?.away).toBe(false);
        });
    });

    describe("the minutes of a hold", () => {
        function waitingTable(): LobbyTable {
            const chairs = [
                chairOf(0, { is_away: true, hold_seconds_left: 300 }),
                chairOf(1, { occupant_name: null, occupant_kind: null }),
                chairOf(2, { is_mine: true, hold_seconds_left: 240 }),
            ];
            return tableOf({ dealt: false, game_number: 0, chairs });
        }

        it("says them on every away chair, the own one and the others'", () => {
            const seats = cardOf(waitingTable(), NOW, 0).seats;

            expect(seats[0]?.hold?.note).toBe("noch 5 Min");
            expect(seats[2]?.hold?.note).toBe("noch 4 Min");
            expect(seats[1]?.hold).toBeNull();
        });

        it("titles the own chair as the own place and another chair as that person's place", () => {
            const seats = cardOf(waitingTable(), NOW, 0).seats;

            expect(seats[2]?.hold?.title).toBe("Dein Platz wird in 4 Minuten frei");
            expect(seats[0]?.hold?.title).toBe("Annas Platz wird in 5 Minuten frei");
        });

        it("titles the place of a person whose name ends in a sibilant with an apostrophe", () => {
            const table = tableOf({
                dealt: false,
                game_number: 0,
                chairs: [chairOf(0, { occupant_name: "Max", is_away: true, hold_seconds_left: 300 })],
            });

            expect(cardOf(table, NOW, 0).seats[0]?.hold?.title).toBe("Max' Platz wird in 5 Minuten frei");
        });

        it("counts down with the time the page has held the list", () => {
            expect(cardOf(waitingTable(), NOW, 61 * SECOND).seats[2]?.hold?.note).toBe("noch 3 Min");
            expect(cardOf(waitingTable(), NOW, 239 * SECOND).seats[2]?.hold?.note).toBe("noch 1 Min");
        });

        it("says one minute in the singular", () => {
            expect(cardOf(waitingTable(), NOW, 239 * SECOND).seats[2]?.hold?.title).toBe(
                "Dein Platz wird in 1 Minute frei",
            );
        });

        it("says nothing for a hold that ran out", () => {
            expect(cardOf(waitingTable(), NOW, 240 * SECOND).seats[2]?.hold).toBeNull();
        });

        it("says nothing for a free chair", () => {
            const free = chairOf(1, { occupant_name: null, occupant_kind: null, hold_seconds_left: 240 });
            const table = tableOf({ chairs: [chairOf(0), free, chairOf(2, { is_mine: true })] });

            expect(cardOf(table, NOW, 0).seats[1]?.hold).toBeNull();
        });

        it("says nothing where the stream sends no hold", () => {
            expect(cardOf(tableOf(), NOW, 0).seats[0]?.hold).toBeNull();
        });
    });

    describe("the chips", () => {
        const own = (overrides: Partial<LobbyChair>) => [
            chairOf(0),
            chairOf(1),
            chairOf(2, { is_mine: true, ...overrides }),
        ];

        it.each([
            ["turn", "Du bist dran"],
            ["give_up", "Du bist dran"],
        ] as const)("says Du bist dran, in accent, when the stream waits on %s", (waitsOn, text) => {
            const chips = cardOf(tableOf({ awaits_you: true, waits_on: waitsOn }), NOW, 0).chips;

            expect(chips).toEqual([{ kind: "turn", text, accent: true }]);
        });

        it.each(["kontra", "end_proposal"] as const)("draws no chip for a question of %s", (waitsOn) => {
            expect(cardOf(tableOf({ awaits_you: true, waits_on: waitsOn }), NOW, 0).chips).toEqual([]);
        });

        it("draws no chip for another person's turn or a passed-in pause", () => {
            const chairs = [chairOf(0, { is_turn: true }), chairOf(1), chairOf(2, { is_mine: true })];

            expect(cardOf(tableOf({ chairs }), NOW, 0).chips).toEqual([]);
        });

        it("says Ergebnis wartet in accent while the own Weiter is not given", () => {
            const table = tableOf({ result_waits: true, waits_on: "result", awaits_you: true, chairs: own({}) });

            expect(cardOf(table, NOW, 0).chips).toEqual([{ kind: "result", text: "Ergebnis wartet", accent: true }]);
        });

        it("turns Ergebnis wartet neutral once the own Weiter is given", () => {
            const table = tableOf({ result_waits: true, chairs: own({ ready: true }) });

            expect(cardOf(table, NOW, 0).chips).toEqual([{ kind: "result", text: "Ergebnis wartet", accent: false }]);
        });

        it("says Serie vorbei, in accent until the own Neue Serie is given and neutral after", () => {
            const waiting = tableOf({ result_waits: true, series_over: true, awaits_you: true, chairs: own({}) });
            const given = tableOf({ result_waits: true, series_over: true, chairs: own({ ready: true }) });

            expect(cardOf(waiting, NOW, 0).chips).toEqual([{ kind: "seriesOver", text: "Serie vorbei", accent: true }]);
            expect(cardOf(given, NOW, 0).chips).toEqual([{ kind: "seriesOver", text: "Serie vorbei", accent: false }]);
        });

        it.each([
            { own_seat: "has answered a proposal before its Weiter", ready: false, awaited: false, accent: false },
            { own_seat: "owes an answer after its Weiter", ready: true, awaited: true, accent: true },
        ])(
            "keeps Ergebnis wartet, accented only while awaited: the own seat $own_seat",
            ({ ready, awaited, accent }) => {
                const waitsOn = awaited ? "end_proposal" : null;
                const table = tableOf({
                    result_waits: true,
                    awaits_you: awaited,
                    waits_on: waitsOn,
                    chairs: own({ ready }),
                });

                expect(cardOf(table, NOW, 0).chips).toEqual([{ kind: "result", text: "Ergebnis wartet", accent }]);
            },
        );

        it("says when the table ends, neutral, after what waits", () => {
            const table = tableOf({
                result_waits: true,
                awaits_you: true,
                chairs: own({}),
                ends_at: new Date(NOW + 12 * DAY + HOUR).toISOString(),
            });

            expect(cardOf(table, NOW, 0).chips.map((chip) => [chip.kind, chip.text, chip.accent])).toEqual([
                ["result", "Ergebnis wartet", true],
                ["ends", "endet in 12 Tagen", false],
            ]);
        });
    });
});

class FakeEventSource {
    static opened: FakeEventSource[] = [];
    onerror: (() => void) | null = null;
    readonly listeners = new Map<string, (event: MessageEvent<string>) => void>();
    close = vi.fn();
    constructor(readonly url: string) {
        FakeEventSource.opened.push(this);
    }
    addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
        this.listeners.set(type, listener);
    }
    send(type: string, data: string) {
        this.listeners.get(type)?.({ data } as MessageEvent<string>);
    }
}

describe("openCardOf", () => {
    it("titles the entry with the opener's name and shows the series and the watchers", () => {
        const card = openCardOf(openTableOf({ watchers: 3 }), 0);

        expect(card).toMatchObject({
            id: "c".repeat(32),
            title: "Toms Tisch",
            progress: "36 Spiele",
            watchers: 3,
            openLabel: null,
        });
        expect(card.private).toBe(false);
    });

    it("lists the seated names in chair order and makes every free chair a control named after the table", () => {
        const card = openCardOf(openTableOf(), 0);

        expect(card.seats.map((seat) => seat.name)).toEqual(["Anna", "Ben", "Frei"]);
        expect(card.seats.map((seat) => seat.sitLabel)).toEqual([null, null, "Toms Tisch: hinsetzen"]);
    });

    it("offers no chair at a full table", () => {
        const chairs = [
            openChairOf(0),
            openChairOf(1),
            openChairOf(2, { occupant_name: "Cleo", occupant_kind: "person" }),
        ];

        const card = openCardOf(openTableOf({ free_chairs: 0, chairs }), 0);

        expect(card.seats.map((seat) => seat.sitLabel)).toEqual([null, null, null]);
    });

    it("counts an away chair's hold down between two lists", () => {
        const chairs = [openChairOf(0, { is_away: true, hold_seconds_left: 240 }), openChairOf(1), openChairOf(2)];

        const seat = openCardOf(openTableOf({ chairs }), 60 * SECOND).seats[0];

        expect(seat).toMatchObject({ away: true, hold: { note: "noch 3 Min" } });
    });

    it("names the official rules when none is on and each rule that is", () => {
        const kontra = { sayer: "any-opponent", reach: "kontra-re", deadline: "own-card" } as const;

        expect(openCardOf(openTableOf(), 0).rules.map((rule) => rule.word)).toEqual(["Offiziell"]);
        expect(openCardOf(openTableOf({ options: { ...OFFICIAL, kontra } }), 0).rules.map((rule) => rule.word)).toEqual(
            ["Kontra"],
        );
    });

    it.each([
        [{ waiting_seat: 2 }, [{ kind: "gameWaits", text: "Spiel wartet", accent: true }]],
        [{ ends_at: "2026-12-01T00:00:00Z" }, [{ kind: "paused", text: "pausiert", accent: false }]],
        [{}, []],
    ])("draws the chips of %o", (state, chips) => {
        expect(openCardOf(openTableOf(state), 0).chips).toEqual(chips);
    });
});

describe("sceneOf", () => {
    it.each([
        ["before either list came", null, null, "pending"],
        ["with only the own list came and empty", [], null, "pending"],
        ["with only the open list came and empty", null, [], "pending"],
        ["with both lists empty", [], [], "empty"],
        ["with an own table before the open list came", [1], null, "open"],
        ["with an open table before the own list came", null, [1], "open"],
        ["with an own table and no open table", [1], [], "open"],
        ["with an open table and no own table", [], [1], "open"],
    ] as const)("draws the page %s as the %s scene", (_when, mine, open, scene) => {
        expect(sceneOf(mine, open)).toBe(scene);
    });
});

describe("watchLobby", () => {
    beforeEach(() => {
        vi.useFakeTimers();
        FakeEventSource.opened = [];
        vi.stubGlobal("EventSource", FakeEventSource);
        vi.stubGlobal("document", {
            visibilityState: "visible",
            addEventListener: vi.fn(),
            removeEventListener: vi.fn(),
        });
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.unstubAllGlobals();
    });

    it("opens the lobby stream and hands over the tables of each mine event", () => {
        const onMine = vi.fn();
        watchLobby(onMine, vi.fn(), vi.fn(), vi.fn());
        const table = tableOf();

        FakeEventSource.opened[0]?.send("mine", JSON.stringify({ tables: [table] }));

        expect(FakeEventSource.opened[0]?.url).toBe(LOBBY_EVENTS_PATH);
        expect(onMine).toHaveBeenCalledWith([table]);
    });

    it("hands over the tables of each open event", () => {
        const onOpen = vi.fn();
        watchLobby(vi.fn(), onOpen, vi.fn(), vi.fn());
        const table = openTableOf();

        FakeEventSource.opened[0]?.send("open", JSON.stringify({ tables: [table] }));

        expect(onOpen).toHaveBeenCalledWith([table]);
    });

    it("reports the line as there once an event arrived", () => {
        const onConnection = vi.fn();
        watchLobby(vi.fn(), vi.fn(), onConnection, vi.fn());

        FakeEventSource.opened[0]?.send("mine", JSON.stringify({ tables: [] }));

        expect(onConnection).toHaveBeenLastCalledWith(true);
    });

    it("reports the line as lost and opens a new stream by itself after a failure", async () => {
        const onConnection = vi.fn();
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ status: 200 }));
        watchLobby(vi.fn(), vi.fn(), onConnection, vi.fn());

        FakeEventSource.opened[0]?.onerror?.();
        await vi.advanceTimersByTimeAsync(40_000);

        expect(onConnection).toHaveBeenCalledWith(false);
        expect(FakeEventSource.opened).toHaveLength(2);
        expect(vi.mocked(fetch).mock.calls[0]?.[0]).toBe(LOBBY_EVENTS_PATH);
    });

    it("tells the page that the account holds as many streams as it may, and opens a new stream by itself", async () => {
        const onRefusal = vi.fn();
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ status: 429 }));
        watchLobby(vi.fn(), vi.fn(), vi.fn(), onRefusal);

        FakeEventSource.opened[0]?.onerror?.();
        await vi.advanceTimersByTimeAsync(40_000);

        expect(onRefusal.mock.calls).toEqual([["tooMany"]]);
        expect(FakeEventSource.opened).toHaveLength(2);
    });

    it("reloads the page when the session ended, to the sign-in", async () => {
        const reload = vi.fn();
        vi.stubGlobal("location", { reload });
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ status: 401 }));
        watchLobby(vi.fn(), vi.fn(), vi.fn(), vi.fn());

        FakeEventSource.opened[0]?.onerror?.();
        await vi.advanceTimersByTimeAsync(0);

        expect(reload).toHaveBeenCalledOnce();
        expect(FakeEventSource.opened).toHaveLength(1);
    });
});
