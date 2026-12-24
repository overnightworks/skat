"""Skat's transactions around webauth's Postgres session store: its accounts, the session transaction, the serialised
sign-in entry and the sweep of expired sessions.
"""

import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from webauth.ports import AccountEvent, AccountEventKind, AccountKind, AccountTheme, StoreUnavailableError
from webauth.postgres import PostgresSessionStore
from webauth.testing.store_contract import STORE_CHECKS, StoreAdapter

from skat.store.accounts import PostgresAccounts
from skat.store.migrate import SIGN_IN_LOCK_KEY, create_store_engine
from skat.store.schema import accounts, sessions
from skat.store.sign_in import PostgresSignInStores
from skat.web.sign_in import LoggingAuditSink
from tests.support.polling import poll_until
from tests.support.postgres import row_count

pytestmark = pytest.mark.integration

NOW = datetime(2026, 11, 14, 12, tzinfo=UTC)
LIFETIME = timedelta(days=30)
SUBJECT = "subject-anna"
WAIT_DEADLINE_SECONDS = 10


class RecordingAudit:
    def __init__(self, failure=None):
        self.events = []
        self.failure = failure

    def account_event(self, event):
        if self.failure is not None:
            raise self.failure
        self.events.append(event)


class AuditCountingTheStoredAccounts:
    """Records each event beside the accounts another connection reads at the moment the event is reported."""

    def __init__(self, engine):
        self.engine = engine
        self.reports = []

    def account_event(self, event):
        self.reports.append((event, row_count(self.engine, accounts)))


@pytest.fixture
def audit():
    return RecordingAudit()


@pytest.fixture
def stores(engine, audit):
    return PostgresSignInStores(engine, audit=audit)


@dataclass(frozen=True)
class TransactionOnTheSameDatabase:
    """Builds a sign-in transaction in a process that shares nothing with the test, as the contract's second
    process needs it.
    """

    database_url: str

    def __call__(self):
        return PostgresSignInStores(create_store_engine(self.database_url), audit=LoggingAuditSink()).transaction


def created_event(subject=SUBJECT):
    return AccountEvent(kind=AccountEventKind.USER_CREATED, actor_id=None, subject_id=subject, role="user")


def new_session(entry, subject=SUBJECT, *, created_at=NOW, lifetime=LIFETIME):
    return entry.sessions.create(
        subject,
        session_id=f"session-{uuid.uuid4().hex}",
        now=created_at,
        expires_at=created_at + lifetime,
        refresh_token=SecretStr("refresh-token"),
        id_token=SecretStr("id-token"),
        account_language="de",
        account_theme=AccountTheme.DARK,
    )


def sign_in(stores, subject=SUBJECT, **session_options):
    """A first or further sign-in as the library enters it: the account is created when it is not there."""
    with stores.transaction() as entry:
        if entry.accounts.get(subject) is None:
            entry.accounts.create_for_subject(subject, "Anna", "user", AccountKind.PERSON)
            entry.audit.account_event(created_event(subject))
        return new_session(entry, subject, **session_options)


def loaded_session(stores, session_id):
    with stores.session_transaction() as sessions:
        return sessions.load(session_id)


def an_entry_waits_for_the_lock(engine):
    with engine.connect() as connection:
        waiting = connection.execute(
            text(
                "SELECT count(*) FROM pg_locks"
                " WHERE locktype = 'advisory' AND NOT granted"
                " AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
                " AND (classid::bigint << 32) | objid::bigint = :key"
            ),
            {"key": SIGN_IN_LOCK_KEY},
        ).scalar_one()
    return waiting > 0


class TestTheStoreContract:
    @pytest.mark.parametrize("check", STORE_CHECKS, ids=lambda check: check.name)
    def test_keeps_the_duty_of_the_ports(self, check, engine, stores, database_url):
        with engine.execution_options(isolation_level="AUTOCOMMIT").connect() as committing:
            adapter = StoreAdapter(
                accounts=PostgresAccounts(committing),
                sessions=PostgresSessionStore(committing, PostgresAccounts(committing), sessions),
                transaction=stores.transaction,
                transaction_in_another_process=TransactionOnTheSameDatabase(database_url),
            )

            check.run(adapter)


class TestASignInEntry:
    def test_that_raises_after_creating_an_account_and_a_session_stores_nothing_and_reports_no_event(
        self, engine, stores, audit
    ):
        def failing_sign_in():
            with stores.transaction() as entry:
                entry.accounts.create_for_subject(SUBJECT, "Anna", "user", AccountKind.PERSON)
                new_session(entry)
                entry.audit.account_event(created_event())
                raise RuntimeError("the entry fails")

        with pytest.raises(RuntimeError, match="the entry fails"):
            failing_sign_in()

        assert (row_count(engine, accounts), row_count(engine, sessions), audit.events) == (0, 0, [])

    def test_reports_each_event_once_and_only_after_another_connection_reads_its_rows(self, engine):
        audit = AuditCountingTheStoredAccounts(engine)
        stores = PostgresSignInStores(engine, audit=audit)

        sign_in(stores)
        sign_in(stores)

        assert audit.reports == [(created_event(), 1)]

    def test_whose_audit_sink_raises_stays_stored_and_raises_the_sinks_error(self, engine, stores, audit):
        audit.failure = RuntimeError("the sink fails")

        with pytest.raises(RuntimeError, match="the sink fails"):
            sign_in(stores)

        assert (row_count(engine, accounts), row_count(engine, sessions)) == (1, 1)

    def test_of_a_subjects_first_sign_in_on_two_apps_at_once_stores_one_account_and_both_sessions(self, engine, audit):
        first_has_read = threading.Event()
        second_has_read = threading.Event()
        failures = []

        def first_sign_in(stores, has_read, creates_when):
            try:
                with stores.transaction() as entry:
                    known = entry.accounts.get(SUBJECT)
                    has_read.set()
                    creates_when()
                    if known is None:
                        entry.accounts.create_for_subject(SUBJECT, "Anna", "user", AccountKind.PERSON)
                    new_session(entry)
            except Exception as failure:
                failures.append(failure)

        def once_the_second_has_read_or_waits_for_the_lock():
            # Without the lock the second entry reads no account; with it the second entry waits outside.
            poll_until(
                lambda: second_has_read.is_set() or an_entry_waits_for_the_lock(engine),
                within=WAIT_DEADLINE_SECONDS,
                what="the second entry's read or its wait for the lock",
            )

        first = threading.Thread(
            target=first_sign_in,
            args=(
                PostgresSignInStores(engine, audit=audit),
                first_has_read,
                once_the_second_has_read_or_waits_for_the_lock,
            ),
        )
        second = threading.Thread(
            target=first_sign_in,
            args=(PostgresSignInStores(engine, audit=audit), second_has_read, lambda: None),
        )
        first.start()
        assert first_has_read.wait(WAIT_DEADLINE_SECONDS)
        second.start()
        threads = [first, second]
        for thread in threads:
            thread.join(WAIT_DEADLINE_SECONDS)

        assert (failures, row_count(engine, accounts), row_count(engine, sessions)) == ([], 1, 2)


def cut_every_other_connection(engine):
    with engine.connect() as cutter:
        cutter.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
        )
        cutter.commit()


@pytest.fixture
def cut_connection(engine):
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        cut_every_other_connection(engine)
        yield connection


def _enter_the_sign_in_transaction(stores):
    with stores.transaction():
        pytest.fail("the entry opened")


def _enter_the_session_transaction(stores):
    with stores.session_transaction():
        pytest.fail("the transaction opened")


class TestAnUnreachableDatabase:
    @pytest.fixture
    def nowhere(self):
        engine = create_store_engine("postgresql://nobody:none@127.0.0.1:1/none")
        yield PostgresSignInStores(engine, audit=RecordingAudit())
        engine.dispose()

    @pytest.mark.parametrize(
        "enter",
        [_enter_the_session_transaction, _enter_the_sign_in_transaction, lambda stores: stores.delete_expired(NOW)],
        ids=["the session transaction", "the sign-in transaction", "the expiry sweep"],
    )
    def test_raises_store_unavailable_when_the_transaction_cannot_be_opened(self, nowhere, enter):
        with pytest.raises(StoreUnavailableError):
            enter(nowhere)

    @pytest.mark.parametrize(
        "call",
        [lambda entry: entry.accounts.get(SUBJECT), lambda entry: entry.sessions.load("session-unknown")],
        ids=["an account call", "a session call"],
    )
    def test_raises_store_unavailable_from_a_call_after_the_connection_was_cut(self, engine, stores, call):
        def cut_then_call():
            with stores.transaction() as entry:
                cut_every_other_connection(engine)
                call(entry)

        with pytest.raises(StoreUnavailableError):
            cut_then_call()

    @pytest.mark.parametrize(
        "call",
        [
            lambda accounts: accounts.get(SUBJECT),
            lambda accounts: accounts.create_for_subject(SUBJECT, "Anna", "user", AccountKind.PERSON),
            lambda accounts: accounts.set_role(SUBJECT, "admin"),
            lambda accounts: accounts.set_kind(SUBJECT, AccountKind.AGENT),
        ],
        ids=["get", "create_for_subject", "set_role", "set_kind"],
    )
    def test_raises_store_unavailable_from_an_account_call_on_a_cut_connection(self, cut_connection, call):
        with pytest.raises(StoreUnavailableError):
            call(PostgresAccounts(cut_connection))

    def test_raises_store_unavailable_and_reports_no_event_when_a_sign_in_entry_cannot_commit(
        self, engine, stores, audit
    ):
        def create_then_cut():
            with stores.transaction() as entry:
                entry.accounts.create_for_subject(SUBJECT, "Anna", "user", AccountKind.PERSON)
                entry.audit.account_event(created_event())
                cut_every_other_connection(engine)

        with pytest.raises(StoreUnavailableError):
            create_then_cut()

        assert (row_count(engine, accounts), audit.events) == (0, [])

    def test_raises_store_unavailable_when_a_session_transaction_cannot_commit(self, engine, stores):
        def write_then_cut():
            with stores.session_transaction() as sessions:
                sessions.delete("session-unknown")
                cut_every_other_connection(engine)

        with pytest.raises(StoreUnavailableError):
            write_then_cut()


class TestAnAccount:
    def test_changes_its_role_and_its_kind_and_keeps_the_rest(self, stores):
        sign_in(stores)

        with stores.transaction() as entry:
            entry.accounts.set_role(SUBJECT, "admin")
            changed = entry.accounts.set_kind(SUBJECT, AccountKind.AGENT)

        assert (changed.id, changed.username, changed.role, changed.kind) == (
            SUBJECT,
            "Anna",
            "admin",
            AccountKind.AGENT,
        )


class TestTheStoredSession:
    def test_is_loaded_with_its_raw_id_its_account_and_its_tokens(self, stores):
        session = sign_in(stores)

        loaded = loaded_session(stores, session.id)

        assert loaded is not None
        assert (loaded.id, loaded.user.id, loaded.user.kind, loaded.account_language, loaded.account_theme) == (
            session.id,
            SUBJECT,
            AccountKind.PERSON,
            "de",
            AccountTheme.DARK,
        )
        assert (loaded.created_at, loaded.expires_at) == (NOW, NOW + LIFETIME)
        assert (loaded.refresh_token, loaded.id_token) == (SecretStr("refresh-token"), SecretStr("id-token"))

    def test_of_another_app_is_seen_renewed_and_ended_by_the_app_asked_next(self, engine, audit):
        first, second = (PostgresSignInStores(engine, audit=audit) for _ in range(2))
        session = sign_in(first)

        with first.session_transaction() as sessions:
            sessions.touch(session.id, expires_at=NOW + 2 * LIFETIME)
        seen_renewed = loaded_session(second, session.id).expires_at
        with first.session_transaction() as sessions:
            sessions.delete(session.id)

        assert (seen_renewed, loaded_session(second, session.id)) == (NOW + 2 * LIFETIME, None)


class TestTheExpirySweep:
    def test_deletes_the_expired_sessions_and_keeps_the_live_ones_and_a_second_run_deletes_none(self, engine, audit):
        first_app, second_app = (PostgresSignInStores(engine, audit=audit) for _ in range(2))
        expired = sign_in(first_app, created_at=NOW - 2 * LIFETIME)
        live = sign_in(first_app, created_at=NOW)

        deleted_by_first = first_app.delete_expired(NOW)
        deleted_by_second = second_app.delete_expired(NOW)

        assert (deleted_by_first, deleted_by_second) == (1, 0)
        assert (loaded_session(first_app, expired.id), loaded_session(first_app, live.id) is not None) == (None, True)
