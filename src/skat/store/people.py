"""What Skat holds about a person, for webauth's people routes, which `WebAuth.install(..., people=)` mounts.

`find_person` is the one list of the places that name a person or an agent; the export shows them. The dry run and the
erasure answer nothing yet: each fails, so its route answers a plain 500 and changes nothing.
"""

from contextlib import contextmanager
from functools import cache, partial
from typing import TYPE_CHECKING, Any, Final, NoReturn, override

from sqlalchemy import ARRAY, and_, any_, exists, literal, or_, select, union
from webauth.ports import PersonHoldings
from webauth.postgres import database_errors_as_store_errors

from skat.engine.narrowing import instance_of
from skat.store.accounts import PostgresAccounts
from skat.store.auction import auction_plans
from skat.store.game_list import game_list, read_game_cards, read_game_list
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
    from collections.abc import Generator, Sequence

    from sqlalchemy import Column, ColumnElement, Row, Select, Table
    from sqlalchemy.engine import Connection, Engine
    from webauth.ports import HeldExport

_SEATS: Final = (
    (game_list.c.seat_1_account, game_list.c.seat_1_name),
    (game_list.c.seat_2_account, game_list.c.seat_2_name),
    (game_list.c.seat_3_account, game_list.c.seat_3_name),
)
# Every column that holds a person's id: a row that holds the subject in one of its table's names her.
_ID_COLUMNS: Final = (
    accounts.c.id,
    rule_sets.c.owner_account,
    web_push_subscriptions.c.account_id,
    auction_plans.c.account_id,
    receipts.c.account_id,
    chairs.c.account_id,
    chairs.c.owner_account,
    chairs.c.held_in_hand,
    chairs.c.turn_state_account,
    chairs.c.continue_account,
    chairs.c.keep_account,
    chair_holds.c.account_id,
    member_book.c.agent_account,
    member_book.c.owner_account,
    member_book.c.inviter_account,
    *(account for account, _ in _SEATS),
)
# The columns that hold a name with no id of its own, matched against the subject's names.
_NAMES_ALONE: Final = (receipts.c.holder, tables.c.closed_by_name, tables.c.opener_name)
# Every column the read finds a person in: a new column that names one belongs in it.
PERSON_COLUMNS: Final[tuple[Column[Any], ...]] = (
    *_ID_COLUMNS,
    *_NAMES_ALONE,
    accounts.c.username,
    chairs.c.display_name,
    chairs.c.former_holder_name,
    *(name for _, name in _SEATS),
    # A send-away's payload names the account sent away.
    receipts.c.payload,
)


def _holds(column: Column[Any], subject: str) -> ColumnElement[bool]:
    return literal(subject) == any_(column) if isinstance(column.type, ARRAY) else column == subject


def _rows_naming(connection: Connection, table: Table, subject: str) -> Sequence[Row[Any]]:
    """The table's rows that hold the subject in one of its id columns, in the order of their key."""
    naming = or_(*(_holds(column, subject) for column in _ID_COLUMNS if column.table is table))
    return connection.execute(select(table).where(naming).order_by(*table.primary_key.columns)).all()


def _tables_opened_by(subject: str) -> Select[tuple[str]]:
    return select(receipts.c.table_id).where(
        receipts.c.account_id == subject, receipts.c.command == CREATE_TABLE_COMMAND
    )


def _names_of(connection: Connection, subject: str) -> frozenset[str]:
    """The username and every name stored beside the subject. An agent is shown by its token's name and not by its
    username, so the username alone would miss it. A chair's former holder is named beside her only where the chair's
    marks hold her alone, and a table's opener only by her own receipt of opening it.
    """
    beside = (
        (accounts.c.username, accounts.c.id == subject),
        (chairs.c.display_name, chairs.c.account_id == subject),
        (chairs.c.former_holder_name, chairs.c.held_in_hand == literal([subject], chairs.c.held_in_hand.type)),
        *((name, account == subject) for account, name in _SEATS),
        (tables.c.opener_name, tables.c.id.in_(_tables_opened_by(subject))),
    )
    stored = union(*(select(column).where(named, column.is_not(None)) for column, named in beside))
    return frozenset(connection.execute(stored).scalars())


def _receipts_of_others(connection: Connection, subject: str, names: frozenset[str]) -> Sequence[Row[Any]]:
    """Others' receipts that hold one of her names as a chair's holder, or that sent her away."""
    sent_away = and_(
        receipts.c.command == SEND_AWAY_COMMAND, receipts.c.payload == receipts.c.table_id + literal(f":{subject}")
    )
    return connection.execute(
        select(receipts)
        .where(receipts.c.account_id != subject, or_(receipts.c.holder.in_(names), sent_away))
        .order_by(*receipts.primary_key.columns)
    ).all()


def _tables_naming(connection: Connection, subject: str, names: frozenset[str]) -> tuple[NamedTable, ...]:
    """The tables she opened or closed. A receipt of its opening says whose a table is; without one the opener's name
    says it.
    """
    unreceipted = ~exists().where(receipts.c.table_id == tables.c.id, receipts.c.command == CREATE_TABLE_COMMAND)
    opened = or_(tables.c.id.in_(_tables_opened_by(subject)), and_(tables.c.opener_name.in_(names), unreceipted))
    closed = tables.c.closed_by_name.in_(names)
    rows = connection.execute(
        select(
            tables.c.id,
            tables.c.opener_name,
            tables.c.closed_by_name,
            opened.label("opened"),
            closed.label("closed"),
        )
        .where(or_(opened, closed))
        .order_by(tables.c.id)
    )
    return tuple(
        NamedTable(
            row.id,
            opened=bool(row.opened),
            closed=bool(row.closed),
            opener_name=row.opener_name if row.opened else None,
            closed_by_name=row.closed_by_name if row.closed else None,
        )
        for row in rows
    )


def _games_of(connection: Connection, subject: str) -> Generator[FoundGame]:
    series = cache(partial(read_game_list, connection))
    for row in _rows_naming(connection, game_list, subject):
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
    chair_rows = _rows_naming(connection, chairs, subject)
    # A chair exists only at a live table.
    live = dict.fromkeys(row.table_id for row in chair_rows if subject in (row.account_id, *row.held_in_hand))
    return PersonPlaces(
        subject=subject,
        names=names,
        account=PostgresAccounts(connection).get(subject),
        rule_sets=_rows_naming(connection, rule_sets, subject),
        push_subscriptions=_rows_naming(connection, web_push_subscriptions, subject),
        auction_plans=_rows_naming(connection, auction_plans, subject),
        receipts=_rows_naming(connection, receipts, subject),
        receipts_of_others=_receipts_of_others(connection, subject, names),
        chairs=chair_rows,
        chair_holds=_rows_naming(connection, chair_holds, subject),
        book_entries=_rows_naming(connection, member_book, subject),
        tables=_tables_naming(connection, subject, names),
        live_tables=tuple(instance_of(read_table_unlocked(connection, table_id), TableRecord) for table_id in live),
        games=tuple(_games_of(connection, subject)),
    )


class SkatPersonHoldings(PersonHoldings):
    """Skat's `PersonHoldings` over the store's engine. An export reads one snapshot and writes nothing; a database
    that cannot be reached raises `StoreUnavailableError`, which webauth answers with 503. An erasure fails in
    `stop_work`, before webauth ends a session and so before it would call `erase`.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @override
    def export(self, subject: str) -> HeldExport:
        with self._snapshot() as connection:
            places = find_person(connection, subject)
        return export_of(places)

    def _unanswered(self, subject: str) -> NoReturn:
        # The message names no subject: it ends up in the log of the failed request.
        raise NotImplementedError("Skat neither counts nor erases a person yet")

    census = stop_work = erase = _unanswered

    @contextmanager
    def _snapshot(self) -> Generator[Connection]:
        """One read-only transaction that reads one snapshot, so a commit meanwhile is in it everywhere or nowhere."""
        snapshots = self._engine.execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
        with database_errors_as_store_errors(), snapshots.begin() as connection:
            yield connection
