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

from skat.engine.deal import SEATS
from skat.engine.narrowing import instance_of
from skat.store.accounts import PostgresAccounts
from skat.store.auction import auction_plans
from skat.store.game_list import game_list, read_game_cards, read_game_list
from skat.store.passed_in_hands import passed_in_hands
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

    from sqlalchemy import Column, ColumnElement, Row, Table
    from sqlalchemy.engine import Connection, Engine
    from webauth.ports import HeldExport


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


_SEATS: Final = (*_seats_of(game_list), *_seats_of(passed_in_hands))
# The queries are built from the columns declared here: a column that names a person belongs in one of these.
# Every column that holds a person's id: a row that holds the subject in one of its table's names her.
ID_COLUMNS: Final = (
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
    # Every table with an id column is read. Its rows reach the export only through a field of PersonPlaces: a new
    # table also needs that field and its section in person_export.py, or its rows are dropped without a word.
    id_tables = dict.fromkeys(column.table for column in ID_COLUMNS)
    naming = {table: _rows_naming(connection, table, subject) for table in id_tables}
    chair_rows = naming[chairs]
    # A chair exists only at a live table.
    live = dict.fromkeys(row.table_id for row in chair_rows if subject in (row.account_id, *row.held_in_hand))
    return PersonPlaces(
        subject=subject,
        names=names,
        account=PostgresAccounts(connection).get(subject),
        rule_sets=naming[rule_sets],
        push_subscriptions=naming[web_push_subscriptions],
        auction_plans=naming[auction_plans],
        receipts=naming[receipts],
        receipts_of_others=_receipts_of_others(connection, subject, names),
        chairs=chair_rows,
        chair_holds=naming[chair_holds],
        book_entries=naming[member_book],
        tables=_tables_naming(connection, subject, names),
        live_tables=tuple(instance_of(read_table_unlocked(connection, table_id), TableRecord) for table_id in live),
        games=tuple(_games_of(connection, subject, naming[game_list])),
        passed_in_hands=naming[passed_in_hands],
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
