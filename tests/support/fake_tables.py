import copy
import itertools
import math
import threading
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import cached_property
from typing import TYPE_CHECKING

from skat.table.game_list import holds_booking
from skat.table.records import (
    Chair,
    EndedTable,
    Ending,
    Nudges,
    Receipt,
    Replay,
    SitDown,
    StandUp,
    TableId,
    TableRecord,
    Visibility,
)
from skat.table.rules import (
    CREATE_TABLE_COMMAND,
    STAND_UP,
    EmptyWait,
    current_series_of,
    played_series_of,
    seat_of,
)
from skat.table.series_end import series_asked_at
from skat.table.service import TableService
from skat.table.transactions import (
    DuplicateReceiptError,
    HeldChair,
    LiveAsk,
    OccupiedChair,
    PausedFacts,
    TableVersion,
)
from tests.support.attendance import streaming
from tests.support.seated_tables import MOZART, table_id_of

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from agents.calling import BookEntry

    from skat.table.game_cards import GameCards
    from skat.table.records import PlayedSeries


class FreeChairReadyError(Exception):
    """The store's check refuses a free chair that is ready."""


class DealtWithoutTimeError(Exception):
    """The store's check refuses a dealt table that holds no last played time."""


class FakeTableStore:
    """The transaction port in memory: a block that raises leaves the store as it found it.

    `clock` is the store's own clock, on which a chair hold, a next-deal pause and an empty table's wait fall due.
    """

    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.clock = clock
        self.holds: dict[tuple[str, str], datetime] = {}
        self.next_deals: dict[str, datetime] = {}
        self.tables: dict[str, TableRecord | EndedTable] = {}
        self.receipts: dict[tuple[str, str], Receipt] = {}
        self.ended_at: dict[str, datetime] = {}
        self.with_games: set[str] = set()
        self.recorded_series: dict[str, PlayedSeries] = {}
        self.ended_ask_due: dict[str, datetime] = {}
        self.empty_since_by_table: dict[str, datetime | None] = {}
        self.last_played_at: dict[str, datetime] = {}
        self.opener_names: dict[str, str] = {}
        self.book: dict[tuple[str, str], BookEntry] = {}
        self._transaction_lock = threading.RLock()

    @contextmanager
    def begin(self) -> Iterator[FakeTableStore]:
        with self._transaction_lock:
            yield from self._transaction()

    def _transaction(self) -> Iterator[FakeTableStore]:
        before = copy.deepcopy(
            (
                self.tables,
                self.receipts,
                self.ended_at,
                self.with_games,
                self.recorded_series,
                self.ended_ask_due,
                self.empty_since_by_table,
                self.last_played_at,
                self.opener_names,
                self.book,
                self.holds,
                self.next_deals,
            )
        )
        try:
            yield self
        except BaseException:
            (
                self.tables,
                self.receipts,
                self.ended_at,
                self.with_games,
                self.recorded_series,
                self.ended_ask_due,
                self.empty_since_by_table,
                self.last_played_at,
                self.opener_names,
                self.book,
                self.holds,
                self.next_deals,
            ) = before
            raise

    def replay(self, account_id: str, command_id: str) -> Replay | None:
        receipt = self.receipts.get((account_id, command_id))
        if receipt is None:
            return None
        return Replay(
            receipt.command, receipt.payload, self.tables[receipt.table_id.value], receipt.refusal, receipt.holder
        )

    def table(self, table_id: TableId) -> TableRecord | EndedTable | None:
        return self.tables.get(table_id.value)

    def unlocked_table(self, table_id: TableId) -> TableRecord | EndedTable | None:
        return self.table(table_id)

    def game_cards(self, table_id: TableId, series_number: int, number: int) -> GameCards | None:
        table = self.table(table_id)
        played = None if table is None else played_series_of(table)
        if played is None or played.number != series_number or not 1 <= number <= len(played.game_list):
            return None
        return played.game_list[number - 1].cards

    def locked_table(self, table_id: TableId) -> TableRecord | None:
        table = self.table(table_id)
        return table if isinstance(table, TableRecord) else None

    def save_table(self, table: TableRecord, *, played_at: datetime | None) -> None:
        if any(chair.ready and chair.occupant is None for chair in table.chairs):
            message = f"table {table.id.value} would keep a free chair ready"
            raise FreeChairReadyError(message)
        if played_at is not None:
            self.last_played_at[table.id.value] = played_at
        if table.dealer is not None and table.id.value not in self.last_played_at:
            message = f"table {table.id.value} is dealt and holds no last played time"
            raise DealtWithoutTimeError(message)
        self._record_series(table)
        self.tables[table.id.value] = table

    def _record_series(self, table: TableRecord) -> None:
        """Keep what outlives the record's series, as the store's rows do: that a game was played, and the latest
        series with a game or a booking.
        """
        played = current_series_of(table)
        if played.game_list:
            self.with_games.add(table.id.value)
        if played.game_list or holds_booking(played):
            self.recorded_series[table.id.value] = played

    def save_turn_state(self, table_id: TableId, chair: Chair) -> None:
        table = self.tables[table_id.value]
        assert isinstance(table, TableRecord)
        chairs = tuple(chair if each.seat == chair.seat else each for each in table.chairs)
        self.tables[table_id.value] = replace(table, chairs=chairs)

    def save_nudges(self, table_id: TableId, seat: int, nudges: Nudges) -> None:
        table = self.tables[table_id.value]
        assert isinstance(table, TableRecord)
        chairs = tuple(replace(each, nudges=nudges) if each.seat == seat else each for each in table.chairs)
        self.tables[table_id.value] = replace(table, chairs=chairs)

    def add_table(self, table: TableRecord, opener_name: str) -> None:
        self.tables[table.id.value] = table
        self.opener_names[table.id.value] = opener_name

    def played_before(self, cutoff: datetime) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id, played_at in sorted(self.last_played_at.items())
            if played_at <= cutoff and isinstance(self.tables[table_id], TableRecord)
        )

    def end_table(self, table_id: TableId, at: datetime, ending: Ending) -> None:
        table = self.tables[table_id.value]
        # A scenario plants records past `save_table`, so the ending one is recorded here too.
        self._record_series(table)
        self.tables[table_id.value] = EndedTable(
            table.id, table.version + 1, ending, self.recorded_series.get(table_id.value)
        )
        self.ended_at[table_id.value] = at
        if table.ask_due_at is not None:
            self.ended_ask_due[table_id.value] = table.ask_due_at
        self.holds = {key: due for key, due in self.holds.items() if key[0] != table_id.value}
        self.last_played_at.pop(table_id.value, None)
        self.opener_names.pop(table_id.value, None)
        self.next_deals.pop(table_id.value, None)
        self.book = {key: entry for key, entry in self.book.items() if key[0] != table_id.value}
        self.receipts = {
            key: receipt
            for key, receipt in self.receipts.items()
            if receipt.table_id != table_id or receipt.command == CREATE_TABLE_COMMAND
        }

    def forget_ended_before(self, cutoff: datetime) -> int:
        due = {table_id for table_id, at in self.ended_at.items() if at <= cutoff}
        deleted = len(due - self.with_games)
        for table_id in due - self.with_games:
            del self.tables[table_id], self.ended_at[table_id]
            self.receipts = {
                key: receipt for key, receipt in self.receipts.items() if receipt.table_id.value != table_id
            }
            self.ended_ask_due.pop(table_id, None)
        for table_id in due & self.with_games:
            ended = self.tables[table_id]
            self.tables[table_id] = replace(ended, ending=replace(ended.ending, closed_by_name=None))
        return deleted

    def empty_wait(self, table_id: TableId, empty_seconds: int) -> EmptyWait:
        since = self.empty_since_by_table.get(table_id.value)
        if since is None:
            return EmptyWait.UNSET
        return EmptyWait.UP if since + timedelta(seconds=empty_seconds) <= self.clock() else EmptyWait.RUNNING

    def paused_facts(self, table_id: TableId) -> PausedFacts:
        return PausedFacts(self.last_played_at.get(table_id.value), self.opener_names.get(table_id.value))

    def stamp_empty_since(self, table_id: TableId) -> None:
        self.empty_since_by_table[table_id.value] = self.clock()

    def clear_empty_since(self, table_id: TableId) -> None:
        self.empty_since_by_table[table_id.value] = None

    def due_empty_tables(self, empty_seconds: int, limit: int) -> tuple[TableId, ...]:
        waiting = sorted(
            (since, table.id.value)
            for table in self.tables.values()
            if isinstance(table, TableRecord) and table.dealer is None
            if (since := self.empty_since_by_table.get(table.id.value)) is not None
            if since + timedelta(seconds=empty_seconds) <= self.clock()
        )
        return tuple(TableId(table_id) for _, table_id in waiting[:limit])

    def unstamped_tables(self) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id, table in sorted(self.tables.items())
            if isinstance(table, TableRecord)
            and table.dealer is None
            and self.empty_since_by_table.get(table_id) is None
        )

    def store_next_deal(self, table_id: TableId, seconds: float, *, replace: bool) -> None:
        table = self.tables.get(table_id.value)
        if (
            isinstance(table, TableRecord)
            and table.dealer is not None
            and (replace or table_id.value not in self.next_deals)
        ):
            self.next_deals[table_id.value] = self.clock() + timedelta(seconds=seconds)

    def locked_next_deal_due(self, table_id: TableId) -> bool:
        due_at = self.next_deals.get(table_id.value)
        return due_at is not None and due_at <= self.clock()

    def delete_next_deal(self, table_id: TableId) -> None:
        self.next_deals.pop(table_id.value, None)

    def due_next_deals(self, limit: int) -> tuple[TableId, ...]:
        due = sorted((due_at, table_id) for table_id, due_at in self.next_deals.items() if due_at <= self.clock())
        return tuple(TableId(table_id) for _, table_id in due[:limit])

    def due_asks(self, now: datetime, limit: int) -> tuple[TableId, ...]:
        live = {
            table_id: table.ask_due_at
            for table_id, table in self.tables.items()
            if isinstance(table, TableRecord) and table.ask_due_at is not None
        }
        due = sorted((at, table_id) for table_id, at in (live | self.ended_ask_due).items() if at <= now)
        return tuple(TableId(table_id) for _, table_id in due[:limit])

    def store_ask_due(self, table_id: TableId, at: datetime | None) -> None:
        table = self.tables.get(table_id.value)
        if isinstance(table, TableRecord):
            self.tables[table_id.value] = replace(table, ask_due_at=at)
        elif at is None:
            self.ended_ask_due.pop(table_id.value, None)
        elif table is not None:
            self.ended_ask_due[table_id.value] = at

    def live_end_asks(self) -> tuple[LiveAsk, ...]:
        return tuple(
            LiveAsk(table.id, asked_at)
            for table in self.tables.values()
            if isinstance(table, TableRecord) and table.series is not None
            if (asked_at := series_asked_at(table.series)) is not None
        )

    def hold_due(self, table_id: str, account_id: str) -> None:
        """Store a hold of the account's chair whose deadline has passed, as a scenario's arrangement."""
        self.holds[table_id, account_id] = self.clock() - timedelta(seconds=1)

    def shared_seated(self, table_id: TableId, account_id: str) -> bool | None:
        table = self.locked_table(table_id)
        if table is None:
            return None
        return seat_of(table, account_id) is not None

    def store_leave(self, table_id: TableId, account_id: str, hold_seconds: float, *, newest_wins: bool) -> None:
        if (newest_wins or (table_id.value, account_id) not in self.holds) and any(
            chair.table_id == table_id and chair.account_id == account_id for chair in self._occupied_chairs()
        ):
            self.holds[table_id.value, account_id] = self.clock() + timedelta(seconds=hold_seconds)

    def delete_hold(self, table_id: TableId, account_id: str) -> None:
        self.holds.pop((table_id.value, account_id), None)

    def locked_hold_due(self, table_id: TableId, account_id: str) -> bool:
        due_at = self.holds.get((table_id.value, account_id))
        return due_at is not None and due_at <= self.clock()

    def due_holds(self, limit: int) -> tuple[HeldChair, ...]:
        now = self.clock()
        due = sorted((due_at, key) for key, due_at in self.holds.items() if due_at <= now)
        return tuple(HeldChair(TableId(table_id), account_id) for _, (table_id, account_id) in due[:limit])

    def hold_seconds_left(self, table_id: TableId) -> dict[str, int]:
        now = self.clock()
        return {
            account_id: max(0, math.ceil((due_at - now).total_seconds()))
            for (at_table, account_id), due_at in self.holds.items()
            if at_table == table_id.value
        }

    def _occupied_chairs(self) -> tuple[OccupiedChair, ...]:
        return tuple(
            OccupiedChair(table.id, chair.occupant.account_id)
            for table in self.tables.values()
            if isinstance(table, TableRecord)
            for chair in table.chairs
            if chair.occupant is not None
        )

    @staticmethod
    def _version_of(table: TableRecord) -> TableVersion:
        stated = tuple(chair.turn_state.stated_at for chair in table.chairs if chair.turn_state is not None)
        nudged = tuple(
            chair.nudges.last_at
            for chair in table.chairs
            if chair.nudges is not None and chair.nudges.version == table.version
        )
        return TableVersion(table.id, table.version, stated, nudged)

    def tables_of(self, account_id: str) -> tuple[TableVersion, ...]:
        return tuple(
            self._version_of(table)
            for table in sorted(self.tables.values(), key=lambda each: each.id.value)
            if isinstance(table, TableRecord)
            if any(chair.occupant is not None and chair.occupant.account_id == account_id for chair in table.chairs)
        )

    def open_table_ids(self) -> tuple[TableId, ...]:
        return tuple(
            table.id
            for table in sorted(self.tables.values(), key=lambda each: each.id.value)
            if isinstance(table, TableRecord) and table.visibility is Visibility.OPEN
        )

    def versions_of(self, table_ids: Iterable[TableId]) -> tuple[TableVersion, ...]:
        wanted = {table_id.value for table_id in table_ids}
        return tuple(
            self._version_of(table)
            for table in sorted(self.tables.values(), key=lambda each: each.id.value)
            if isinstance(table, TableRecord) and table.id.value in wanted
        )

    def chairs_taken_by(self, table_ids: Iterable[TableId], account_ids: frozenset[str]) -> frozenset[OccupiedChair]:
        wanted = {table_id.value for table_id in table_ids}
        return frozenset(
            chair
            for chair in self._occupied_chairs()
            if chair.table_id.value in wanted and chair.account_id in account_ids
        )

    def locked_book_entry(self, table_id: TableId, agent_account: str) -> BookEntry | None:
        return self.book.get((table_id.value, agent_account))

    def locked_book_entries_of(self, agent_account: str) -> dict[TableId, BookEntry]:
        return {
            TableId(at_table): entry
            for (at_table, account), entry in sorted(self.book.items())
            if account == agent_account
        }

    def locked_book_entries_at(self, table_id: TableId) -> dict[str, BookEntry]:
        return {
            account: entry for (at_table, account), entry in sorted(self.book.items()) if at_table == table_id.value
        }

    def save_book_entry(self, table_id: TableId, agent_account: str, entry: BookEntry) -> None:
        self.book[table_id.value, agent_account] = entry

    def book_accounts_at(self, table_id: TableId) -> frozenset[str]:
        return frozenset(account for (at_table, account) in self.book if at_table == table_id.value)

    def add_receipt(self, receipt: Receipt) -> None:
        key = (receipt.account_id, receipt.command_id)
        if key in self.receipts:
            raise DuplicateReceiptError
        self.receipts[key] = receipt


def in_memory_tables() -> TableService:
    return TableService(FakeTableStore())


def numbered_service(store, random_source=None):
    """A service on `store` whose tables are numbered from 1 and whose draws come from `random_source`, for a fixture
    named `service`.
    """
    numbers = itertools.count(1)
    return TableService(store, new_table_id=lambda: table_id_of(next(numbers)), random_source=random_source)


class ServiceScene:
    """The base of a scene of a table service on a `FakeTableStore`: the scene has a `store`, a `service`, a `table_id`
    and a clock `now` it moves.
    """

    store: FakeTableStore
    service: TableService
    table_id: str
    now: datetime

    # a counter of the scenes' commands; the web base counts its own table's
    @cached_property
    def commands(self):
        return itertools.count(1)

    @property
    def table(self):
        return self.store.tables[self.table_id]

    def standing(self, agent=MOZART):
        return self.service.standings_of(agent.account_id, serves_view=False, streaming=None)

    def sit(self, person, seat):
        return self.service.sit(person, SitDown(f"command-{next(self.commands)}", self.table_id, seat), streaming())

    def stand(self, person):
        return self.service.run(STAND_UP, person, StandUp(f"command-{next(self.commands)}", self.table_id), streaming())

    def at(self, moment: datetime):
        self.now = moment
        return self

    def snapshot(self):
        return copy.deepcopy((self.store.tables, self.store.book))
