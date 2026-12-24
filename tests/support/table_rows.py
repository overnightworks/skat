import threading
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING, NoReturn

import pytest
from sqlalchemy import TextClause, delete, event, func, insert, select, text, update
from sqlalchemy import column as sql_column
from sqlalchemy import table as sql_table
from sqlalchemy.sql.util import find_tables

from skat.store.schema import (
    accounts,
    chair_holds,
    chairs,
    metadata,
    next_deals,
    rule_sets,
    serving_revisions,
    sessions,
    tables,
    web_push_subscriptions,
)
from tests.support.faulty_tables import HANG_DEADLINE_SECONDS
from tests.support.polling import first_within

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from sqlalchemy import Column

POSTGRES_EMPTY_SECONDS = 1


class WorkInAThread(threading.Thread):
    """Runs `work` in a thread and keeps its result in `outcome`; a failure of `work` is raised by `join`."""

    def __init__(self, work: Callable[[], object]) -> None:
        super().__init__()
        self._work = work
        self.outcome: list[object] = []
        self.failure: BaseException | None = None

    def run(self) -> None:
        try:
            self.outcome.append(self._work())
        except BaseException as error:
            self.failure = error

    def join(self, timeout: float | None = None) -> None:
        super().join(timeout)
        if self.failure is not None:
            raise self.failure


def rows_of(engine, table_id: str) -> dict[str, list[tuple[object, ...]]]:
    """Every row of the store that belongs to the table, in every store table that belongs to a table."""
    with engine.connect() as connection:
        return {
            each.name: [
                tuple(row)
                for row in connection.execute(
                    select(each)
                    .where((each.c.id if each is tables else each.c.table_id) == table_id)
                    .order_by(*each.primary_key.columns)
                )
            ]
            for each in metadata.sorted_tables
            if each not in {rule_sets, accounts, sessions, serving_revisions, web_push_subscriptions}
        }


@contextmanager
def store_tables_touched(engine) -> Iterator[set[str]]:
    """The names of the store tables the statements run on the engine meanwhile read, lock or write, subqueries
    included; a statement of raw SQL adds its text, since its tables cannot be told apart.
    """
    touched: set[str] = set()

    def note(_connection, statement, *_arguments) -> None:
        if isinstance(statement, TextClause):
            touched.add(statement.text)
        else:
            touched.update(table.name for table in find_tables(statement, include_crud=True))

    event.listen(engine, "before_execute", note)
    try:
        yield touched
    finally:
        event.remove(engine, "before_execute", note)


def every_row(engine) -> dict[str, list[str]]:
    """Every row of every table the schema declares, to compare the store before and after."""
    with engine.connect() as connection:
        return {each.name: sorted(map(repr, connection.execute(select(each)))) for each in metadata.sorted_tables}


def keyed_rows(engine) -> dict[str, dict[tuple[object, ...], dict[str, object]]]:
    """Every row of every table the schema declares, by its primary key and, where it declares none, by all of the
    row, to tell a row that is gone from one that changed.
    """
    with engine.connect() as connection:
        return {
            each.name: {
                tuple(row[column.name] for column in (each.primary_key.columns or each.columns)): dict(row)
                for row in connection.execute(select(each)).mappings()
            }
            for each in metadata.sorted_tables
        }


def text_columns(connection) -> list[tuple[str, str]]:
    """Every text and text array column of the database, as its table's and its own name."""
    columns = connection.execute(
        text(
            "SELECT table_name, column_name FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND udt_name IN ('text', '_text', 'varchar')"
        )
    )
    return [(row.table_name, row.column_name) for row in columns]


def text_cells(engine) -> list[tuple[str, str]]:
    """Every stored text of every text column of the database, each as `table.column` and its value."""
    with engine.connect() as connection:
        cells: list[tuple[str, str]] = []
        for table_name, column_name in text_columns(connection):
            of_the_table = select(sql_column(column_name)).select_from(sql_table(table_name))
            for value in connection.execute(of_the_table).scalars():
                held = value if isinstance(value, list) else [value]
                cells += [(f"{table_name}.{column_name}", each) for each in held if each is not None]
    return cells


def refuse_deleting_receipts(engine) -> None:
    """Make the database fail every deletion of a receipt, as a fault in the middle of a longer change does."""
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE FUNCTION refuse_deletion() RETURNS trigger LANGUAGE plpgsql"
                " AS $$ BEGIN RAISE 'the deletion fails'; END $$"
            )
        )
        connection.execute(
            text("CREATE TRIGGER refuse BEFORE DELETE ON receipts FOR EACH ROW EXECUTE FUNCTION refuse_deletion()")
        )


def statements_of[Answer](
    engine, call: Callable[[], Answer], after_statement: Callable[[int], None] = lambda _number: None
) -> tuple[int, Answer]:
    """What `call` answers on the engine, with `after_statement` run after each statement it sends there, and how many
    it sent.
    """
    sent: list[None] = []

    def note(*_arguments) -> None:
        sent.append(None)
        after_statement(len(sent))

    event.listen(engine, "after_cursor_execute", note)
    try:
        answer = call()
    finally:
        event.remove(engine, "after_cursor_execute", note)
    return len(sent), answer


def stored_value[Value](engine, column: Column[Value], table_id: str) -> Value | None:
    """The value the column holds in the table's one row of its store table, or None without such a row."""
    with engine.connect() as connection:
        return connection.execute(select(column).where(column.table.c.table_id == table_id)).scalar_one_or_none()


def table_value[Value](engine, column: Column[Value], table_id: str) -> Value:
    """The value the column holds in the one row of the `tables` table that has the id."""
    with engine.connect() as connection:
        return connection.execute(select(column).where(tables.c.id == table_id)).scalar_one()


def chair_columns(engine, table_id: str, *columns: Column[object]) -> dict[int, tuple[object, ...]]:
    """The stored values of the named columns of each of the table's chairs, by seat."""
    with engine.connect() as connection:
        return {
            row.seat: tuple(row)[1:]
            for row in connection.execute(select(chairs.c.seat, *columns).where(chairs.c.table_id == table_id))
        }


def put_another_account_in_the_chair(engine, table_id: str, seat: int) -> None:
    """Another account takes the chair's row behind the store's back, as a release that does not know a column of
    the chair would seat it.
    """
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE chairs SET account_id = 'account-other', display_name = 'Other'"
                " WHERE table_id = :table_id AND seat = :seat"
            ),
            {"table_id": table_id, "seat": seat},
        )


def wait_until_a_session_waits_for_a_lock(
    engine, reader: threading.Thread, deadline_seconds: float = HANG_DEADLINE_SECONDS, *, sessions: int = 1
) -> None:
    """Returns when `sessions` sessions wait for a lock, the one the reader works in among them.

    The caller holds the lock the reader needs until this returns, so a reader that is blocked stays visible to the
    poll; the reader ending first therefore means it never waited. That fails the test: with the reader's own
    failure when it is a `WorkInAThread` that failed. A reader still running at the hang deadline fails it too."""
    # Each poll needs its own snapshot of the activity view: inside one transaction PostgreSQL keeps the first.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as watcher:

        def a_session_waits() -> bool:
            if not reader.is_alive():
                fail_without_a_wait(reader)
            waiting = watcher.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            ).scalar_one()
            return waiting >= sessions

        if first_within(a_session_waits, within=deadline_seconds):
            return
    fail_without_a_wait(reader)


def fail_without_a_wait(reader: threading.Thread) -> NoReturn:
    if isinstance(reader, WorkInAThread) and reader.failure is not None:
        raise reader.failure
    pytest.fail("the reader ended or hung without a session waiting for a lock")


def hold_due_in(engine, table_id, account_id, seconds):
    """A hold of the account's chair that the store finds due `seconds` from now; a negative count is overdue."""
    with engine.begin() as connection:
        connection.execute(delete(chair_holds).where(chair_holds.c.account_id == account_id))
        connection.execute(
            insert(chair_holds).values(
                table_id=table_id.value,
                account_id=account_id,
                due_at=func.now() + timedelta(seconds=seconds),
            )
        )


def lapse_the_empty_wait(engine, table_id):
    """Make the wait of a table in Postgres up: its stamp is the database clock's, so it is moved back."""
    with engine.begin() as connection:
        connection.execute(
            update(tables)
            .where(tables.c.id == str(table_id))
            .values(empty_since=func.now() - func.make_interval(0, 0, 0, 0, 0, 0, POSTGRES_EMPTY_SECONDS + 1))
        )


def pause_due_in(engine, table_id, seconds):
    with engine.begin() as connection:
        connection.execute(
            update(next_deals)
            .where(next_deals.c.table_id == table_id.value)
            .values(due_at=func.now() + timedelta(seconds=seconds))
        )
