"""Skat's transactions around webauth's Postgres session store: a session is read in one, and a sign-in entry, which
runs one at a time across pods, is another. Skat opens and commits them; webauth commits nothing.
"""

from contextlib import contextmanager
from typing import TYPE_CHECKING

from webauth.ports import DeferredAudit
from webauth.postgres import PostgresSessionStore, database_errors_as_store_errors, delete_expired, sign_in_entry

from skat.store.accounts import PostgresAccounts
from skat.store.migrate import SIGN_IN_LOCK_KEY
from skat.store.schema import sessions

if TYPE_CHECKING:
    from collections.abc import Generator
    from datetime import datetime

    from sqlalchemy import Engine
    from sqlalchemy.engine import Connection
    from webauth.ports import AuditSink, SignInStores

__all__ = ["PostgresSignInStores"]


class _ReportedOnSuccess:
    """One block's account events, which reach `sink` when the block ends without an exception."""

    def __init__(self, sink: AuditSink) -> None:
        self._sink = sink
        self._events = DeferredAudit()

    def __enter__(self) -> DeferredAudit:
        return self._events

    def __exit__(self, failure_type: type[BaseException] | None, *_: object) -> None:
        if failure_type is None:
            self._events.flush_to(self._sink)


class PostgresSignInStores:
    """The sessions and accounts over one engine: `session_transaction` for the session gate, `transaction` for the
    sign-in routes and `delete_expired` for the sweep, each one database transaction of its own. A database failure,
    that of opening or committing the transaction included, raises webauth's store errors.
    """

    def __init__(self, engine: Engine, *, audit: AuditSink) -> None:
        self._engine = engine
        self._audit = audit

    @contextmanager
    def _begin(self) -> Generator[Connection]:
        with database_errors_as_store_errors(), self._engine.begin() as connection:
            yield connection

    @contextmanager
    def session_transaction(self) -> Generator[PostgresSessionStore]:
        with self._begin() as connection:
            yield PostgresSessionStore(connection, PostgresAccounts(connection), sessions)

    @contextmanager
    def transaction(self) -> Generator[SignInStores]:
        """One sign-in entry under the advisory lock every sign-in entry of this app's pods takes on its database. Its
        events reach the sink once the entry has committed, so an entry that stores nothing reports none, and a sink
        that fails leaves the entry stored.
        """
        with (
            _ReportedOnSuccess(self._audit) as events,
            self._begin() as connection,
            sign_in_entry(
                connection,
                advisory_lock_key=SIGN_IN_LOCK_KEY,
                accounts=PostgresAccounts(connection),
                audit=events,
                sessions_table=sessions,
            ) as stores,
        ):
            yield stores

    def delete_expired(self, now: datetime) -> int:
        """Deletes the sessions expired at `now` and returns how many went; a repeat deletes none."""
        with self._begin() as connection:
            return delete_expired(connection, sessions, now)
