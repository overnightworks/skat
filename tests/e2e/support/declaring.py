import itertools
import json
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, ClassVar, NamedTuple, TypedDict

from playwright.sync_api import expect

from skat.engine.bidding import VALID_BIDS
from skat.store.tables import PostgresTableTransactions
from skat.table.records import TableId
from skat.web.auction import TABLE_AUCTION_BID_SUFFIX, TABLE_AUCTION_HOLD_SUFFIX, TABLE_AUCTION_PASS_SUFFIX
from skat.web.declaring import (
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
)
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.raw_http import RawSession, TableViews
from tests.e2e.support.tables import (
    chair_of,
    expect_every_page_to_show_the_turn_at,
    expect_the_table_shown,
    open_new_table,
    open_table_with_options,
    sit_through_the_api,
    table_id_of,
    watch,
)
from tests.support.payload_cards import wire_cards
from tests.support.played_game import after_a_game

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from playwright.sync_api import Locator, Page

    from skat.table.game_list import ListEntry
    from skat.table.records import TableRecord
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

TAKE_SKAT = text(SOURCE_LANGUAGE, "declare.takeSkat")
PUT_BACK = text(SOURCE_LANGUAGE, "declare.putBack")
ANNOUNCE = text(SOURCE_LANGUAGE, "declare.announceGame")
HAND = text(SOURCE_LANGUAGE, "declare.hand")
SCHNEIDER = text(SOURCE_LANGUAGE, "declare.levelSchneider")
SCHWARZ = text(SOURCE_LANGUAGE, "declare.levelSchwarz")
OUVERT_RUNG = text(SOURCE_LANGUAGE, "declare.levelOuvert")
NULL_GAME = text(SOURCE_LANGUAGE, "game.null")
NULL_OUVERT = text(SOURCE_LANGUAGE, "game.ouvertName", game=NULL_GAME)
GAME_NAMES = [
    *(text(SOURCE_LANGUAGE, key) for key in ("game.karo", "game.herz", "game.pik", "game.kreuz", "game.grand")),
    NULL_GAME,
    NULL_OUVERT,
]
CONTROL_NAMES = [TAKE_SKAT, HAND, PUT_BACK, ANNOUNCE, SCHNEIDER, SCHWARZ, OUVERT_RUNG, *GAME_NAMES]
LAMPE_TAKE_SKAT = text(SOURCE_LANGUAGE, "declare.takeTheSkat")
LAMPE_PLAY_HAND = text(SOURCE_LANGUAGE, "declare.playHand")
LAMPE_GAME_NAMES = [name for name in GAME_NAMES if name != NULL_OUVERT]
PLAYS = text(SOURCE_LANGUAGE, "table.plays")
CARDS_IN_A_HAND = 10
CARDS_AFTER_THE_TAKE = 12
command_numbers = itertools.count(1)
# The seat that opens a dealt table and the two seats that join it unless a test names them: every helper shares them.
DEFAULT_OPENER = "anna"
DEFAULT_JOINERS = ("ben", "cleo")
DECLARING_STEP_SUFFIXES = {
    "take": TABLE_DECLARING_TAKE_SUFFIX,
    "put_back": TABLE_DECLARING_PUT_BACK_SUFFIX,
    "declare": TABLE_DECLARING_DECLARE_SUFFIX,
}


class DeclaringKeys(NamedTuple):
    """The names a look gives the declarer's keys: the two steps before a game, the games, and every control."""

    take: str
    hand: str
    games: list[str]
    controls: list[str]


# Today's surface draws Hand as a step key and Null ouvert as a tile; lampe draws Hand as the level the Hand step ticks.
_KEYS = {
    Look.TODAY: DeclaringKeys(TAKE_SKAT, HAND, GAME_NAMES, CONTROL_NAMES),
    Look.LAMPE: DeclaringKeys(
        LAMPE_TAKE_SKAT,
        LAMPE_PLAY_HAND,
        LAMPE_GAME_NAMES,
        [
            LAMPE_TAKE_SKAT,
            LAMPE_PLAY_HAND,
            PUT_BACK,
            ANNOUNCE,
            HAND,
            SCHNEIDER,
            SCHWARZ,
            OUVERT_RUNG,
            *LAMPE_GAME_NAMES,
        ],
    ),
}


# The key that takes the skat in the Ramsch's stage; lampe's names the act as its declarer's key does.
_PUSH_TAKE = {Look.TODAY: text(SOURCE_LANGUAGE, "push.takeSkat"), Look.LAMPE: LAMPE_TAKE_SKAT}


def push_take_name(person: Page) -> str:
    """The name of the key that takes the skat in the Ramsch's stage on `person`'s own look."""
    return on_its_look(person, Family.PUSH, _PUSH_TAKE)


def push_take_key(person: Page) -> Locator:
    """The key that takes the skat in the Ramsch's stage."""
    return button_of(person, push_take_name(person))


def keys_of(person: Page) -> DeclaringKeys:
    """The names of the declarer's keys on `person`'s own look."""
    return on_its_look(person, Family.DECLARING, _KEYS)


class DeclaringStaging(TypedDict, total=False):
    """What a test names of the table it deals; what it leaves out, the table's own defaults decide."""

    console: bool
    joiners: tuple[str, str]
    opener_name: str
    running_points: bool


class AuctionCall(NamedTuple):
    """One call of an auction: the seat's position at the table, the call's path and the value of a bid."""

    position: str
    suffix: str
    value: int | None = None


def bids(position: str, value: int) -> AuctionCall:
    return AuctionCall(position, TABLE_AUCTION_BID_SUFFIX, value)


def holds(position: str) -> AuctionCall:
    return AuctionCall(position, TABLE_AUCTION_HOLD_SUFFIX)


def passes(position: str) -> AuctionCall:
    return AuctionCall(position, TABLE_AUCTION_PASS_SUFFIX)


def button_of(person: Page, name: str) -> Locator:
    return person.get_by_role("button", name=name, exact=True)


def take_key(person: Page) -> Locator:
    return button_of(person, keys_of(person).take)


def hand_key(person: Page) -> Locator:
    return button_of(person, keys_of(person).hand)


def expect_no_controls(person: Page) -> None:
    for name in keys_of(person).controls:
        expect(button_of(person, name)).to_have_count(0)


def expect_the_declarer_mark_at(person: Page, seat: int) -> None:
    """One chair on the page carries „spielt“, and it is the chair of `seat`."""
    expect(person.get_by_text(PLAYS, exact=True)).to_have_count(1)
    expect(chair_of(person, seat).get_by_text(PLAYS, exact=True)).to_have_count(1)


def bid_value(value: int) -> str:
    return text(SOURCE_LANGUAGE, "table.bidValue", value=str(value))


def chooses(name: str) -> str:
    return text(SOURCE_LANGUAGE, "table.chooses", name=name)


def discards(name: str) -> str:
    return text(SOURCE_LANGUAGE, "table.discards", name=name)


def reload_and_wait(person: Page) -> None:
    person.reload()
    expect_the_table_shown(person)


class DeclaringTable(TableViews):
    """A dealt table: three browsers at their chairs, one watching, and the declarer known by API, not by the page."""

    declarer_position = "middlehand"
    options: ClassVar[Mapping[str, object]] = {}
    # The middlehand holds the highest bid there is, so any game the page declares lies below it.
    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[-1]),
        passes("forehand"),
        passes("rearhand"),
    )

    def __init__(
        self,
        open_person: Callable[..., Page],
        server: RunningServer,
        member_of: Callable[[Page], SignedInMember],
        page_errors: list[str],
        form_factor: dict[str, Any],
        *,
        console: bool = True,
        hold_the_others_clock: bool = False,
        joiners: tuple[str, str] = DEFAULT_JOINERS,
        opener_name: str = DEFAULT_OPENER,
        running_points: bool = False,
    ) -> None:
        self.server = server
        opener = self._person(open_person, opener_name, page_errors, form_factor, console)
        path = self._open_table(opener, server, member_of, running_points=running_points)
        self.table_id = table_id_of(path)
        self.api_path = f"{TABLES_PATH}/{self.table_id}"
        people = {1: opener}
        for seat, username in zip((2, 3), joiners, strict=True):
            person = self._person(open_person, username, page_errors, form_factor, console)
            watch(person, server, path)
            # The sit that fills the third chair deals, so the chairs read below hold the hands once it is answered.
            sit_through_the_api(person, server, path, seat)
            people[seat] = person
        self.watcher = self._person(open_person, "dora", page_errors, form_factor, console)
        watch(self.watcher, server, path)
        self.sessions = {seat: RawSession(server, member_of(person)) for seat, person in people.items()}
        self.people = people
        seat_at = self._seat_at()
        self._name_the_declarer(seat_at)
        if hold_the_others_clock:
            self._hold_the_clock_of(*self.others, self.watcher)
        self._win_the_auction(seat_at)

    def bid_the_next_hand(self) -> None:
        """The auction of the hand dealt after a result, won by the seat at the declarer's position."""
        seat_at = self._seat_at()
        self._name_the_declarer(seat_at)
        self._win_the_auction(seat_at)

    def _seat_at(self) -> dict[str, int]:
        return {chair["hand"]["position"]: chair["seat"] for chair in self.chairs()}

    def _name_the_declarer(self, seat_at: dict[str, int]) -> None:
        """The seat at the table's declarer position declares."""
        self.declarer_seat = seat_at[self.declarer_position]
        self.declarer = self.people[self.declarer_seat]
        self.others = [person for seat, person in self.people.items() if seat != self.declarer_seat]

    def _open_table(
        self, opener: Page, server: RunningServer, member_of: Callable[[Page], SignedInMember], *, running_points: bool
    ) -> str:
        """Opens the table through the page, which plays the official rules and the one switch it carries, or, when the
        table names rule `options`, through the API.
        """
        if not self.options:
            return open_new_table(opener, server, running_points=running_points)
        assert not running_points
        return open_table_with_options(opener, server, RawSession(server, member_of(opener)), self.options)

    @staticmethod
    def _person(
        open_person: Callable[..., Page],
        username: str,
        page_errors: list[str],
        form_factor: dict[str, Any],
        console: bool,
    ) -> Page:
        return record_page_errors(open_person(username=username, **form_factor), page_errors, console=console)

    @staticmethod
    def _hold_the_clock_of(*people: Page) -> None:
        """Stops the page's timers, so the moment the auction ends lasts until the test lets time run.

        A fixed time keeps the page's clock on one moment while timers run, so pausing at that moment never
        lies in the past, however long the browser takes between the two calls.
        """
        stopped_at = datetime.now(UTC)
        for person in people:
            person.clock.set_fixed_time(stopped_at)
            person.clock.pause_at(stopped_at)

    def _win_the_auction(self, seat_at: dict[str, int]) -> None:
        """Every call of the auction, after each of which every page shows the turn where the server's answer puts it.

        Each call moves the turn to another seat, so a page that shows it has drawn that call; the last one gives the
        turn to the declarer.
        """
        everyone = [*self.people.values(), self.watcher]
        for call in self.auction:
            answer = self.step(
                seat_at[call.position], call.suffix, **({} if call.value is None else {"value": call.value})
            )
            auction = answer["hand"]["auction"]
            next_seat = self.declarer_seat if auction["awaiting"] is None else auction["turn_seat"]
            expect_every_page_to_show_the_turn_at(everyone, next_seat)

    def step(self, seat: int, suffix: str, **fields: object) -> dict[str, Any]:
        """The table as the server answers the seat's step."""
        session = self.sessions[seat]
        version = json.loads(session.get(self.api_path))["version"]
        return json.loads(
            session.post(
                f"{self.api_path}{suffix}",
                {"command_id": f"declaring-step-{next(command_numbers):04d}", "version": version, **fields},
            )
        )

    def declare_through_the_api(self, *, action: str, **fields: object) -> None:
        self.step(self.declarer_seat, DECLARING_STEP_SUFFIXES[action], **fields)

    def put_the_skat_back(self) -> None:
        """The declarer takes the skat and puts the same two cards back, through the API."""
        self.declare_through_the_api(action="take")
        skat = sorted(self.skat())
        self.declare_through_the_api(action="put_back", cards=[{"suit": suit, "rank": rank} for suit, rank in skat])

    def chairs(self) -> list[dict[str, Any]]:
        return json.loads(self.sessions[1].get(self.api_path))["chairs"]

    def stored(self) -> TableRecord:
        with PostgresTableTransactions(self.server.engine).begin() as transaction:
            stored = transaction.table(TableId(self.table_id))
        assert stored is not None
        return stored

    def list_the_game(self, entry: ListEntry) -> None:
        """Ends the running hand with `entry` as its game, through the store and with the version a move of the table
        raises; the open pages come to its result when their streams read the table again, as they do after a lost
        wake. The game is listed with the names the seats hold, as a game played at this table is.
        """
        record = self.stored()
        seat_names = tuple(chair.occupant.display_name for chair in record.chairs)
        ended = after_a_game(record, replace(entry, seat_names=seat_names))
        with PostgresTableTransactions(self.server.engine).begin() as transaction:
            transaction.save_table(replace(ended, version=ended.version + 1), played_at=None)

    def result_as_sent(self, seat: int) -> dict[str, Any]:
        return json.loads(self.sessions[seat].get(self.api_path))["result"]

    def skat(self) -> set[tuple[str, str]]:
        stored = self.stored().hand
        assert stored is not None
        return wire_cards(stored.skat)

    def skat_points(self) -> int:
        stored = self.stored().hand
        assert stored is not None
        return sum(card.points for card in stored.skat)

    def declaring_as_the_declarer_sees_it(self) -> dict[str, Any]:
        return json.loads(self.sessions[self.declarer_seat].get(self.api_path))["hand"]["declaring"]

    def name_of_the_declarer(self) -> str:
        chairs = json.loads(self.sessions[self.declarer_seat].get(self.api_path))["chairs"]
        return next(chair["occupant_name"] for chair in chairs if chair["seat"] == self.declarer_seat)

    def bid_value(self) -> int:
        return json.loads(self.sessions[self.declarer_seat].get(self.api_path))["hand"]["auction"]["declared"]["value"]
