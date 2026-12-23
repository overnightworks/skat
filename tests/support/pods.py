"""Two real `skat serve` processes on one database and one Redis, and what a test does at them."""

import asyncio
import secrets
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING

import httpx2
from sqlalchemy import func, select, text, update
from sqlalchemy.engine import make_url

from skat.store.migrate import create_store_engine
from skat.store.schema import chair_holds, chairs, next_deals, tables
from skat.store.sign_in import PostgresSignInStores
from skat.table.asking import ASK_AGAIN_AFTER
from skat.table.records import OccupantKind
from skat.web.auction import TABLE_AUCTION_PASS_SUFFIX
from skat.web.constants import ACCOUNT_PATH
from skat.web.nudging import TABLE_NUDGE_SUFFIX
from skat.web.presence_timers import PresenceTimers
from skat.web.sign_in import LoggingAuditSink
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLE_SIT_SUFFIX, TABLES_PATH
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.postgres import created_database
from tests.support.redis import fresh_database_url, settle_lease_epochs
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN, build_sign_in_settings
from tests.support.signed_in import signed_in_member
from tests.support.skat_issuer import configs_built_from
from tests.support.skat_process import SkatProcess
from tests.support.table_rows import stored_value, table_value

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from datetime import datetime
    from pathlib import Path

FETCH = {"accept": "application/json"}
SAME_ORIGIN = {"origin": TEST_PUBLIC_ORIGIN}


SEEDED_AGENT_OWNER = "owner-of-the-seeded-agent"
# The pods' lease and sweeps run short, so a test waits seconds for a lapse and a sweep; a lease outlasts three
# renewals, which a loaded runner may delay.
POD_TIMERS = PresenceTimers(
    stream_lease_lasts=timedelta(seconds=6),
    stream_renewal_every=timedelta(seconds=2),
    lapse_sweep_every=timedelta(seconds=1),
    hold_sweep_every_seconds=1,
)


def new_command_id() -> str:
    return secrets.token_hex(8)


def without_password(database_url: str) -> str:
    return make_url(database_url).set(drivername="postgresql", password=None).render_as_string()


class Pods:
    """Two processes of Skat on one database, and the adapter that seeds the sessions they share."""

    def __init__(
        self, first: SkatProcess, second: SkatProcess, stores: PostgresSignInStores, engine, config, redis_url: str
    ) -> None:
        self.first = first
        self.second = second
        self.redis_url = redis_url
        self.stores = stores
        self.engine = engine
        self._config = config

    def account_status(self, process: SkatProcess, cookie: str) -> int:
        return process.request("GET", ACCOUNT_PATH, cookie=cookie, **FETCH).status_code

    def member(self) -> tuple[str, str]:
        """The cookie header of a new member, and the member's account id."""
        member = signed_in_member(self.stores, self._config)
        return member.session.cookie_header, member.account.id

    def table_opened_by(self, process: SkatProcess, cookie: str) -> str:
        opened = process.request(
            "POST", TABLES_PATH, cookie=cookie, json={"command_id": new_command_id(), "series_length": 3}, **SAME_ORIGIN
        )
        return opened.json()["id"]

    def sit(self, process: SkatProcess, cookie: str, table_id: str, seat: int) -> None:
        sat = process.request(
            "POST",
            f"{TABLES_PATH}/{table_id}{TABLE_SIT_SUFFIX}",
            cookie=cookie,
            json={"command_id": new_command_id(), "seat": seat},
            **SAME_ORIGIN,
        )
        assert sat.status_code == httpx2.codes.OK, sat.text

    def table_at(self, process: SkatProcess, table_id: str, cookie: str) -> dict:
        """The table's view as the process answers it, read once."""
        return process.request("GET", f"{TABLES_PATH}/{table_id}", cookie=cookie, **FETCH).json()

    def three_seated(self, members: list[tuple[str, str]] | None = None) -> tuple[str, list[str]]:
        """A table with three members seated, which deals the first hand: its id and their cookies by seat. The
        `members` are the cookie and account id of each, new ones where none are given.
        """
        cookies = [cookie for cookie, _ in members or [self.member() for _ in range(3)]]
        table_id = self.table_opened_by(self.first, cookies[0])
        for seat in (2, 3):
            self.sit(self.first, cookies[seat - 1], table_id, seat)
        return table_id, cookies

    def pass_turn(self, process: SkatProcess, table_id: str, cookies: list[str]) -> httpx2.Response:
        """The seat whose turn it is in the auction passes through the bid route."""
        view = self.table_at(process, table_id, cookies[0])
        return process.request(
            "POST",
            f"{TABLES_PATH}/{table_id}{TABLE_AUCTION_PASS_SUFFIX}",
            cookie=cookies[view["hand"]["auction"]["turn_seat"] - 1],
            json={"command_id": new_command_id(), "version": view["version"]},
            **SAME_ORIGIN,
        )

    def pass_hand_in(self, process: SkatProcess, table_id: str, cookies: list[str]) -> int:
        """Every seat passes in its turn through the bid route, which ends the hand where nobody bids: the version
        the last pass's answer holds, read without the database, so the pause that follows cannot close first."""
        for _ in cookies:
            passed = self.pass_turn(process, table_id, cookies)
            assert passed.status_code == httpx2.codes.OK, passed.text
        return passed.json()["version"]

    def events_path(self, table_id: str) -> str:
        return f"{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}"

    def table_row(self, table_id: str):
        """The table's stored row: its version, wait and end."""
        with self.engine.connect() as connection:
            return connection.execute(
                select(
                    tables.c.version,
                    tables.c.empty_since,
                    tables.c.empty_seconds,
                    tables.c.ended_at,
                    tables.c.end_reason,
                ).where(tables.c.id == table_id)
            ).one()

    def stored_holds(self, table_id: str) -> frozenset[tuple[str, datetime]]:
        """Each stored hold at the table, as its account and the deadline the store keeps."""
        with self.engine.connect() as connection:
            return frozenset(
                tuple(row)
                for row in connection.execute(
                    select(chair_holds.c.account_id, chair_holds.c.due_at).where(chair_holds.c.table_id == table_id)
                )
            )

    def set_empty_since(self, table_id: str, since) -> None:
        """Store the table's time since when nobody was there, as a pod that is gone left it."""
        with self.engine.begin() as connection:
            connection.execute(update(tables).where(tables.c.id == table_id).values(empty_since=since))

    def seat_agent(self, table_id: str, seat: int) -> str:
        """Seat an agent at the chair, whoever sits there, and answer its account id. The table's next ask falls due one
        pause after the wait began, as the commit of the agent's sitting would store it.
        """
        account_id = f"agent-{secrets.token_hex(8)}"
        with self.engine.begin() as connection:
            connection.execute(
                update(chairs)
                .where(chairs.c.table_id == table_id, chairs.c.seat == seat)
                .values(
                    account_id=account_id,
                    display_name="Nova",
                    occupant_kind=OccupantKind.AGENT.value,
                    owner_account=SEEDED_AGENT_OWNER,
                )
            )
            connection.execute(
                update(tables)
                .where(tables.c.id == table_id)
                .values(ask_due_at=tables.c.waiting_since + timedelta(seconds=ASK_AGAIN_AFTER))
            )
        return account_id

    def ask_claim(self, table_id: str) -> datetime | None:
        """The time the table's next ask's pulse falls due, or None where it has none."""
        return table_value(self.engine, tables.c.ask_due_at, table_id)

    def back_date_the_wait(self, table_id: str, by: timedelta) -> None:
        """Store the table's wait start, the time its next ask falls due and the time of each chair's last nudge `by`
        earlier, as a minute that passed while no process was looking, so a test waits no minute.
        """
        with self.engine.begin() as connection:
            connection.execute(
                update(tables)
                .where(tables.c.id == table_id)
                .values(waiting_since=tables.c.waiting_since - by, ask_due_at=tables.c.ask_due_at - by)
            )
            connection.execute(
                update(chairs).where(chairs.c.table_id == table_id).values(nudged_at=chairs.c.nudged_at - by)
            )

    def nudge(
        self, process: SkatProcess, cookie: str, table_id: str, *, seat: int, version: int, nudges: int
    ) -> httpx2.Response:
        """A person's tap of the bell at `seat`, read at `version` when the seat had `nudges` nudges."""
        return process.request(
            "POST",
            f"{TABLES_PATH}/{table_id}{TABLE_NUDGE_SUFFIX}",
            cookie=cookie,
            json={"version": version, "seat": seat, "nudges": nudges},
            **SAME_ORIGIN,
        )

    def next_deal_due_at(self, table_id: str):
        """When the table's stored pause is over, or None where it has none."""
        return stored_value(self.engine, next_deals.c.due_at, table_id)

    @contextmanager
    def next_deals_held(self) -> Iterator[Callable[[], None]]:
        """No stored pause is dropped until the yielded release is called or the block ends, so none is dealt or lost
        and its due time stays as written.

        The database refuses every delete of a pause, which rolls back the sweeping pod's deal and keeps the row.
        """
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE FUNCTION hold_next_deals() RETURNS trigger LANGUAGE plpgsql AS "
                    "$$ BEGIN RAISE EXCEPTION 'the stored pauses are held'; END $$"
                )
            )
            connection.execute(
                text(
                    "CREATE TRIGGER hold_next_deals BEFORE DELETE ON next_deals "
                    "FOR EACH ROW EXECUTE FUNCTION hold_next_deals()"
                )
            )

        def release() -> None:
            with self.engine.begin() as connection:
                connection.execute(text("DROP TRIGGER IF EXISTS hold_next_deals ON next_deals"))
                connection.execute(text("DROP FUNCTION IF EXISTS hold_next_deals()"))

        try:
            yield release
        finally:
            release()

    def database_now(self):
        with self.engine.connect() as connection:
            return connection.execute(select(func.now())).scalar_one()

    def stop_both(self) -> None:
        """Stop both processes with SIGTERM, as a rollout does."""
        for process in (self.first, self.second):
            process.stop()

    def start_both(self) -> None:
        """Start both stopped processes again on the same settings."""
        for process in (self.first, self.second):
            process.start()

    def watchers_at(self, process: SkatProcess, table_id: str, cookie: str) -> int:
        """How many accounts without a chair the process counts at the table, read once."""
        return process.request("GET", f"{TABLES_PATH}/{table_id}", cookie=cookie, **FETCH).json()["watchers"]

    def seeded_cookie(self) -> tuple[str, str]:
        """The cookie header of a session opened through Skat's stores, and the session's id."""
        member = signed_in_member(self.stores, self._config)
        return member.session.cookie_header, member.session.session_id

    def expiry_of(self, session_id: str) -> object:
        with self.stores.session_transaction() as sessions:
            session = sessions.load(session_id)
        return None if session is None else session.expires_at


@contextmanager
def running_pods(
    postgres_template: str, directory: Path, *, build_directory: Path = FIXTURE_DIRECTORY, **settings: str | int
) -> Iterator[Pods]:
    """Two started processes on a database and a Redis database of their own, with `settings` beside the test's
    sign-in settings, serving the page build in `build_directory`; the processes are killed at the end.
    """
    with created_database(postgres_template) as database_url:
        redis_url = fresh_database_url()
        # A new Redis keeps the rosters of the streams and the agents unsettled for a lease span, and an unsettled
        # roster frees and ends nothing until its subjects are tried again.
        asyncio.run(settle_lease_epochs(redis_url))
        sign_in = build_sign_in_settings(
            directory, database_url=without_password(database_url), redis_url=redis_url, **settings
        )
        engine = create_store_engine(database_url)
        processes = [
            SkatProcess(
                sign_in.environment,
                directory / f"pod-{name}.log",
                presence_timers=POD_TIMERS,
                build_directory=build_directory,
            )
            for name in ("first", "second")
        ]
        try:
            for process in processes:
                process.start()
            yield Pods(
                *processes,
                PostgresSignInStores(engine, audit=LoggingAuditSink()),
                engine,
                configs_built_from(sign_in.settings).web_auth,
                redis_url,
            )
        finally:
            for process in processes:
                process.kill()
            engine.dispose()
