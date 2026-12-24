"""What Skat holds about a person, for webauth's people routes, which `WebAuth.install(..., people=)` mounts.

`find_person` is the one list of the places that name a person or an agent; the export shows them and the dry run
counts them. The erasure answers nothing yet: it fails, so its route answers a plain 500 and changes nothing.
"""

from contextlib import contextmanager
from datetime import UTC, datetime
from functools import cache, partial
from typing import TYPE_CHECKING, Any, Final, NoReturn, override

from sqlalchemy import ARRAY, and_, any_, exists, literal, or_, select, union
from webauth.ports import OthersAction, PersonHoldings
from webauth.postgres import database_errors_as_store_errors

from skat.engine.deal import SEATS
from skat.engine.narrowing import instance_of
from skat.store.accounts import PostgresAccounts
from skat.store.auction import auction_plans
from skat.store.game_list import game_list, read_game_cards, read_game_list
from skat.store.passed_in_hands import passed_in_hands
from skat.store.person_census import REDACTED_INVITATION, Counted, Kind, census_of
from skat.store.person_export import FoundGame, NamedTable, PersonPlaces, export_of
from skat.store.schema import (
    accounts,
    chair_holds,
    chairs,
    member_book,
    receipts,
    rule_sets,
    tables,
    web_push_subscriptions,
)
from skat.store.tables import read_table_unlocked
from skat.table.records import TableRecord
from skat.table.rules import CREATE_TABLE_COMMAND
from skat.table.send_away import SEND_AWAY_COMMAND

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable, Mapping, Sequence

    from sqlalchemy import Column, ColumnElement, Row, Table
    from sqlalchemy.engine import Connection, Engine
    from webauth.ports import HeldExport, PersonCounts


def _holds(column: Column[Any], subject: str) -> ColumnElement[bool]:
    return literal(subject) == any_(column) if isinstance(column.type, ARRAY) else column == subject


def _held_by_the_subject_alone(subject: str) -> ColumnElement[bool]:
    return chairs.c.held_in_hand == literal([subject], chairs.c.held_in_hand.type)


def _opened_by(subject: str) -> ColumnElement[bool]:
    """The tables the subject's own receipt says they opened."""
    opened = select(receipts.c.table_id).where(
        receipts.c.account_id == subject, receipts.c.command == CREATE_TABLE_COMMAND
    )
    return tables.c.id.in_(opened)


def _seats_of(rows: Table) -> tuple[tuple[Column[Any], Column[Any]], ...]:
    """The id and name column of each of the three seats of a table that holds who sat in a hand."""
    return tuple((rows.c[f"seat_{seat}_account"], rows.c[f"seat_{seat}_name"]) for seat in SEATS)


_GAME_SEATS: Final = _seats_of(game_list)
_PASSED_IN_SEATS: Final = _seats_of(passed_in_hands)
_SEATS: Final = (*_GAME_SEATS, *_PASSED_IN_SEATS)
_REDACTED_CHAIR: Final = Counted(Kind.CHAIR, OthersAction.REDACT)
_OWN_CHAIR: Final = Counted(Kind.CHAIR)
# The queries are built from the columns declared here: a column that names a person belongs in one of these.
# Every column that holds a person's id, with what an erasure does to a row that holds the subject there.
ID_COLUMNS: Final[Mapping[Column[Any], Counted]] = {
    accounts.c.id: Counted(Kind.ACCOUNT),
    rule_sets.c.owner_account: Counted(Kind.RULE_SET),
    web_push_subscriptions.c.account_id: Counted(Kind.PUSH_SUBSCRIPTION),
    auction_plans.c.account_id: Counted(Kind.AUCTION_PLAN),
    receipts.c.account_id: Counted(Kind.RECEIPT),
    chairs.c.account_id: _OWN_CHAIR,
    chairs.c.owner_account: Counted(Kind.AGENT, OthersAction.REDACT),
    chairs.c.held_in_hand: _REDACTED_CHAIR,
    chairs.c.turn_state_account: _OWN_CHAIR,
    chairs.c.continue_account: _OWN_CHAIR,
    chairs.c.keep_account: _OWN_CHAIR,
    chair_holds.c.account_id: Counted(Kind.CHAIR_HOLD),
    member_book.c.agent_account: Counted(Kind.INVITATION),
    member_book.c.owner_account: REDACTED_INVITATION,
    member_book.c.inviter_account: REDACTED_INVITATION,
    **{account: Counted(Kind.GAME, OthersAction.REDACT) for account, _ in _GAME_SEATS},
    **{account: Counted(Kind.PASSED_IN_HAND, OthersAction.REDACT) for account, _ in _PASSED_IN_SEATS},
}
# Every column that holds a name stored beside the subject, with the rows in which it is theirs.
NAMES_BESIDE: Final = (
    (accounts.c.username, partial(_holds, accounts.c.id)),
    (chairs.c.display_name, partial(_holds, chairs.c.account_id)),
    (chairs.c.former_holder_name, _held_by_the_subject_alone),
    *((name, partial(_holds, account)) for account, name in _SEATS),
    (tables.c.opener_name, _opened_by),
)
# The columns that hold a name with no id of its own, matched against the subject's names by their table's query.
RECEIPT_NAMES: Final = (receipts.c.holder,)
TABLE_NAMES: Final = (tables.c.opener_name, tables.c.closed_by_name)
# A send-away's payload names the account sent away.
SENT_AWAY_PAYLOAD: Final = receipts.c.payload


def _rows_naming(connection: Connection, table: Table, subject: str) -> Sequence[Row[Any]]:
    """The table's rows that hold the subject in one of its id columns, in the order of their key."""
    naming = or_(*(_holds(column, subject) for column in ID_COLUMNS if column.table is table))
    return connection.execute(select(table).where(naming).order_by(*table.primary_key.columns)).all()


def _names_of(connection: Connection, subject: str) -> frozenset[str]:
    """The username and every name stored beside the subject. An agent is shown by its token's name and not by its
    username, so the username alone would miss it. A chair's former holder is named beside her only where the chair's
    marks hold her alone, and a table's opener only by her own receipt of opening it.
    """
    stored = union(*(select(column).where(theirs(subject), column.is_not(None)) for column, theirs in NAMES_BESIDE))
    return frozenset(connection.execute(stored).scalars())


def _receipts_of_others(connection: Connection, subject: str, names: frozenset[str]) -> Sequence[Row[Any]]:
    """Others' receipts that hold one of her names as a chair's holder, or that sent her away."""
    named = (column.in_(names) for column in RECEIPT_NAMES)
    sent_away = and_(
        receipts.c.command == SEND_AWAY_COMMAND, receipts.c.table_id + literal(f":{subject}") == SENT_AWAY_PAYLOAD
    )
    return connection.execute(
        select(receipts)
        .where(receipts.c.account_id != subject, or_(*named, sent_away))
        .order_by(*receipts.primary_key.columns)
    ).all()


def _tables_naming(connection: Connection, subject: str, names: frozenset[str]) -> tuple[NamedTable, ...]:
    """The tables she opened or closed. A receipt of its opening says whose a table is; without one the opener's name
    says it.
    """
    unreceipted = ~exists().where(receipts.c.table_id == tables.c.id, receipts.c.command == CREATE_TABLE_COMMAND)
    hers: dict[Column[Any], ColumnElement[bool]] = {column: column.in_(names) for column in TABLE_NAMES}
    hers[tables.c.opener_name] = or_(_opened_by(subject), and_(hers[tables.c.opener_name], unreceipted))
    rows = connection.execute(
        select(tables.c.id, *hers, *(where.label(f"{column.name}_is_hers") for column, where in hers.items()))
        .where(or_(*hers.values()))
        .order_by(tables.c.id)
    )
    return tuple(
        NamedTable(
            row.id,
            opened=bool(row.opener_name_is_hers),
            closed=bool(row.closed_by_name_is_hers),
            opener_name=row.opener_name if row.opener_name_is_hers else None,
            closed_by_name=row.closed_by_name if row.closed_by_name_is_hers else None,
        )
        for row in rows
    )


def _games_of(connection: Connection, subject: str, rows: Sequence[Row[Any]]) -> Generator[FoundGame]:
    series = cache(partial(read_game_list, connection))
    for row in rows:
        table_id, series_number, number = str(row.table_id), int(row.series_number), int(row.ordinal)
        entry = series(table_id, series_number)[number - 1]
        yield FoundGame(
            table_id,
            series_number,
            number,
            row.finished_at,
            entry.seat_accounts.index(subject) + 1,
            entry,
            read_game_cards(connection, table_id, series_number, number),
        )


def find_person(connection: Connection, subject: str) -> PersonPlaces:
    """Every place that names the subject, read on `connection` without a lock: its transaction decides whether the
    places are those of one moment.
    """
    names = _names_of(connection, subject)
    id_tables = dict.fromkeys(column.table for column in ID_COLUMNS)
    naming = {table: _rows_naming(connection, table, subject) for table in id_tables}
    # A chair exists only at a live table.
    live = dict.fromkeys(row.table_id for row in naming[chairs] if subject in (row.account_id, *row.held_in_hand))
    agents_only = dict.fromkeys(
        row.table_id for row in naming[chairs] if row.owner_account == subject and row.table_id not in live
    )

    def read_live(table_ids: Iterable[str]) -> tuple[TableRecord, ...]:
        return tuple(instance_of(read_table_unlocked(connection, each), TableRecord) for each in table_ids)

    return PersonPlaces(
        subject=subject,
        names=names,
        account=PostgresAccounts(connection).get(subject),
        rows=naming,
        receipts_of_others=_receipts_of_others(connection, subject, names),
        tables=_tables_naming(connection, subject, names),
        live_tables=read_live(live),
        agents_tables=read_live(agents_only),
        games=tuple(_games_of(connection, subject, naming[game_list])),
    )


_WALL_CLOCK: Final = partial(datetime.now, UTC)


class SkatPersonHoldings(PersonHoldings):
    """Skat's `PersonHoldings` over the store's engine. An export and a census each read one snapshot and write
    nothing; a database that cannot be reached raises `StoreUnavailableError`, which webauth answers with 503. Only the
    erasure is unanswered: it fails in `stop_work`, before webauth ends a session and so before it would call `erase`.
    """

    def __init__(self, engine: Engine, now: Callable[[], datetime] = _WALL_CLOCK) -> None:
        self._engine = engine
        self._now = now

    @override
    def export(self, subject: str) -> HeldExport:
        with self._snapshot() as connection:
            places = find_person(connection, subject)
        return export_of(places)

    @override
    def census(self, subject: str) -> PersonCounts:
        with self._snapshot() as connection:
            places = find_person(connection, subject)
        return census_of(places, ID_COLUMNS, self._now())

    def _unanswered(self, subject: str) -> NoReturn:
        # The message names no subject: it ends up in the log of the failed request.
        raise NotImplementedError("Skat does not erase a person yet")

    stop_work = erase = _unanswered

    @contextmanager
    def _snapshot(self) -> Generator[Connection]:
        """One read-only transaction that reads one snapshot, so a commit meanwhile is in it everywhere or nowhere."""
        snapshots = self._engine.execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
        with database_errors_as_store_errors(), snapshots.begin() as connection:
            yield connection
