"""The way into Skat's people routes, over the app `skat serve` builds on its Postgres, its Redis and the test
issuer.
"""

import asyncio
import io
import json
import time
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from http import HTTPStatus
from typing import TYPE_CHECKING

import httpx2
import logline.testing
import pytest
from agents.calling import BookEntry
from agents.mcp_wire import MCP_ENDPOINT_PATH
from agents.member import StandingState
from fastapi.testclient import TestClient
from sqlalchemy import select
from webauth.admission import AppRole
from webauth.config import installed_web_auth_config
from webauth.people import PEOPLE_PATH_PREFIX
from webauth.ports import AccountKind

from skat.host.main import main
from skat.store.migrate import create_store_engine
from skat.store.schema import accounts, tables
from skat.store.sign_in import PostgresSignInStores
from skat.store.tables import PostgresTableTransactions
from skat.table.records import Actor, Chair, Occupant, OccupantKind, Series, TableId
from skat.web.constants import ACCOUNT_PATH
from skat.web.lobby import LOBBY_EVENTS_PATH
from skat.web.sign_in import LoggingAuditSink
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.e2e.support.listening_agent import ListeningAgent
from tests.support.calls import open_invitation
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.pods import without_password
from tests.support.polling import poll_until
from tests.support.redis import settle_lease_epochs
from tests.support.running_server import STARTED_WITHIN_SECONDS, started_server
from tests.support.seated_tables import a_table, chairs_of
from tests.support.seeded_people import (
    ANNA,
    ANNAS_PUSH_ADDRESS,
    AT,
    BENEDIKT,
    HERS_ONLY,
    OPENED,
    RUNNING,
    a_table_holding_only_a_game_of_hers,
    seed_people,
    store_record,
)
from tests.support.sign_in_settings import (
    ADMIN_GROUP,
    LOGIN_GROUP,
    MCP_CLIENT_ID,
    PEOPLE_ENVIRONMENT,
    TEST_PUBLIC_ORIGIN,
)
from tests.support.signed_in import signed_in_member
from tests.support.skat_issuer import PEOPLE_CALLER_SUBJECT, SkatIssuer
from tests.support.skat_process import LOOPBACK, event_data, free_port
from tests.support.table_rows import every_row, refuse_deleting_receipts, table_value
from tests.web.support.skat import mcp_message

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy import Engine
    from webauth.config import WebAuthConfig

    from tests.support.sign_in_settings import SignInSettings
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.integration

UNKNOWN_SUBJECT = "subject-nobody-has-signed-in-as"
NOVA = "agent-nova"
TITLED = "c" * 32
FETCH = {"accept": "application/json"}


class PeopleCall(Enum):
    EXPORT = ("GET", "{subject}/export")
    DRY_RUN = ("DELETE", "{subject}?dry_run=true")
    ERASURE = ("DELETE", "{subject}")

    def request(self, client: TestClient, subject: str, headers: dict[str, str]):
        method, path = self.value
        return client.request(method, PEOPLE_PATH_PREFIX + path.format(subject=subject), headers=headers)


# What an admitted call answers: the export is built, the dry run counts and the erasure erases.
ADMITTED_ANSWERS = dict.fromkeys(PeopleCall, HTTPStatus.OK)
READS = [PeopleCall.EXPORT, PeopleCall.DRY_RUN]


def bearer(token: str) -> dict[str, str]:
    return {"authorization": f"Bearer {token}"}


@dataclass(frozen=True)
class ServedSkat:
    client: TestClient
    sign_in: SignInSettings
    issuer: SkatIssuer
    stores: PostgresSignInStores
    engine: Engine

    def account_ids(self) -> set[str]:
        with self.engine.connect() as connection:
            return set(connection.execute(select(accounts.c.id)).scalars())

    def signed_in_admin(self) -> SignedInMember:
        """A person with an account and a session, whose account is an admin's."""
        with self.stores.transaction() as entry:
            account = entry.accounts.create_for_subject(
                "subject-anna", "anna", role=AppRole.ADMIN, kind=AccountKind.PERSON
            )
        return signed_in_member(self.stores, installed_web_auth_config(self.client.app), account=account)

    def at_mcp(self, token: str) -> int:
        headers, body = mcp_message("tools/list")
        headers = {**headers, "accept": "application/json, text/event-stream", **bearer(token)}
        return self.client.post(MCP_ENDPOINT_PATH, json=body, headers=headers).status_code


@pytest.fixture
def built(sign_in_settings, database_url, redis_url, monkeypatch):
    """The app `skat serve` builds on this test's database and Redis, with the `people` keys the platform would hand,
    and the issuer it trusts.
    """

    @contextmanager
    def build(people=PEOPLE_ENVIRONMENT, served_database=database_url, **settings):
        sign_in = sign_in_settings(database_url=without_password(served_database), redis_url=redis_url, **settings)
        for name, value in {**sign_in.environment, **people}.items():
            monkeypatch.setenv(name, value)
        issuer = SkatIssuer(sign_in)
        served = []
        with logline.testing.configured("skat"):
            main(
                ["serve"],
                run_server=lambda app, **_options: served.append(app),
                build_directory=FIXTURE_DIRECTORY,
                issuer_calls=issuer.calls,
            )
            (app,) = served
            yield app, sign_in, issuer

    return build


@pytest.fixture
def serving(built, database_url):
    """`skat serve` behind a test client."""

    @contextmanager
    def serve(people=PEOPLE_ENVIRONMENT, served_database=database_url):
        with built(people, served_database) as (app, sign_in, issuer):
            engine = create_store_engine(database_url)
            with TestClient(
                app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False, raise_server_exceptions=False
            ) as client:
                stores = PostgresSignInStores(engine, audit=LoggingAuditSink())
                yield ServedSkat(client, sign_in, issuer, stores, engine)
            engine.dispose()

    return serve


@dataclass(frozen=True)
class ListeningSkat:
    """`skat serve` on a port of its own, so a page's stream stays open while a people call runs."""

    base_url: str
    issuer: SkatIssuer
    stores: PostgresSignInStores
    engine: Engine
    config: WebAuthConfig

    def cookie_of(self, account_id: str) -> str:
        with self.stores.transaction() as entry:
            account = entry.accounts.get(account_id)
        return signed_in_member(self.stores, self.config, account=account).session.cookie_header

    @contextmanager
    def page(self, account_id: str, path: str, event: str | None = None) -> Iterator[Iterator[str]]:
        """The data of the events named `event` of a stream of `path` the account holds open."""
        with httpx2.stream(
            "GET",
            f"{self.base_url}{path}",
            headers={"cookie": self.cookie_of(account_id)},
            timeout=STARTED_WITHIN_SECONDS,
        ) as stream:
            yield event_data(stream.iter_lines(), event)

    def table_page(self, account_id: str, table_id: str):
        return self.page(account_id, f"{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}")

    def erase(self, subject: str) -> int:
        answer = httpx2.delete(
            f"{self.base_url}{PEOPLE_PATH_PREFIX}{subject}",
            headers=bearer(self.issuer.people_token()),
            timeout=STARTED_WITHIN_SECONDS,
        )
        return answer.status_code


@pytest.fixture
def listening(built, database_url, redis_url):
    asyncio.run(settle_lease_epochs(redis_url))
    port = free_port()
    with built(host=LOOPBACK, port=port) as (app, sign_in, issuer):
        engine = create_store_engine(database_url)
        server, thread = started_server(app, sign_in.settings)
        stores = PostgresSignInStores(engine, audit=LoggingAuditSink())
        try:
            yield ListeningSkat(f"http://{LOOPBACK}:{port}", issuer, stores, engine, installed_web_auth_config(app))
        finally:
            server.should_exit = True
            thread.join(STARTED_WITHIN_SECONDS)
            engine.dispose()


def people_token_of(**changes):
    return lambda skat: bearer(skat.issuer.people_token(**changes))


CALLERS = [
    pytest.param(lambda _skat: {}, HTTPStatus.UNAUTHORIZED, id="no token"),
    pytest.param(
        lambda skat: bearer(SkatIssuer(skat.sign_in).people_token()),
        HTTPStatus.UNAUTHORIZED,
        id="a token signed by another key",
    ),
    pytest.param(people_token_of(exp=int(time.time()) - 3600), HTTPStatus.UNAUTHORIZED, id="an expired token"),
    pytest.param(people_token_of(azp=MCP_CLIENT_ID), HTTPStatus.UNAUTHORIZED, id="a token of another client"),
    pytest.param(
        lambda skat: {"cookie": skat.signed_in_admin().session.cookie_header},
        HTTPStatus.UNAUTHORIZED,
        id="an admin's session cookie alone",
    ),
    pytest.param(people_token_of(groups=[LOGIN_GROUP]), HTTPStatus.FORBIDDEN, id="outside the admin group"),
    pytest.param(people_token_of(), None, id="in the admin group"),
    pytest.param(people_token_of(groups=[f"{ADMIN_GROUP}/operators"]), None, id="in a group below the admin group"),
]


@pytest.mark.parametrize("call", PeopleCall)
@pytest.mark.parametrize(("headers_of", "refusal"), CALLERS)
def test_a_people_call_is_admitted_only_with_the_token_of_an_admin_of_the_people_client_and_makes_no_account(
    serving, call, headers_of, refusal
):
    with serving() as skat:
        headers = headers_of(skat)
        before = skat.account_ids()

        answer = call.request(skat.client, UNKNOWN_SUBJECT, headers)

        assert answer.status_code == (refusal or ADMITTED_ANSWERS[call])
        assert skat.account_ids() == before


def test_an_admitted_read_changes_nothing_and_the_persons_session_still_admits_her(serving):
    with serving() as skat:
        person = skat.signed_in_admin()
        token = bearer(skat.issuer.people_token())

        answers = [call.request(skat.client, person.account.id, token).status_code for call in READS]

        still = skat.client.get(ACCOUNT_PATH, headers={**FETCH, "cookie": person.session.cookie_header})
        assert answers == [ADMITTED_ANSWERS[call] for call in READS]
        assert (still.status_code, skat.account_ids()) == (HTTPStatus.OK, {person.account.id})


def test_an_admin_gets_a_zip_whose_export_json_holds_what_skat_keeps_about_the_person(serving):
    with serving() as skat:
        seed_people(skat.engine)
        with skat.stores.transaction() as entry:
            account = entry.accounts.get(ANNA)
        session = signed_in_member(skat.stores, installed_web_auth_config(skat.client.app), account=account).session
        token = skat.issuer.people_token()

        with logline.testing.captured("skat") as logs:
            answer = PeopleCall.EXPORT.request(skat.client, ANNA, bearer(token))

        document = json.loads(zipfile.ZipFile(io.BytesIO(answer.content)).read("export.json"))
        assert (answer.status_code, answer.headers["content-type"]) == (HTTPStatus.OK, "application/zip")
        assert (document["subject"], document["data"]["account"]["username"]) == (ANNA, "Anna")
        assert {"games", "hands", "receipts", "tables", "sessions"} <= document["data"].keys()
        assert {"push_address", "other_account", "session_id"} <= {each["kind"] for each in document["withheld"]}
        cookie = session.cookie_header.partition("=")[2]
        assert [secret for secret in (cookie, token, ANNAS_PUSH_ADDRESS) if secret in json.dumps(document)] == []
        written = json.dumps(logs.all())
        names = (ANNA, PEOPLE_CALLER_SUBJECT, "Anna", ANNAS_PUSH_ADDRESS, token)
        assert [value for value in names if value in written] == []


def test_a_dry_run_answers_the_counts_and_her_sessions_and_logs_no_name(serving):
    with serving() as skat:
        seed_people(skat.engine)
        with skat.stores.transaction() as entry:
            account = entry.accounts.get(ANNA)
        signed_in_member(skat.stores, installed_web_auth_config(skat.client.app), account=account)
        token = skat.issuer.people_token()

        with logline.testing.captured("skat") as logs:
            answer = PeopleCall.DRY_RUN.request(skat.client, ANNA, bearer(token))

        counted = answer.json()
        assert (answer.status_code, counted["subject"], counted["dry_run"]) == (HTTPStatus.OK, ANNA, True)
        assert {(each["kind"], each["count"]) for each in counted["kinds"]} >= {("session", 1), ("receipt", 3)}
        assert {"kind": "table", "count": 3, "action": "redact"} in counted["affects_others"]
        written = json.dumps(logs.all())
        names = (ANNA, PEOPLE_CALLER_SUBJECT, "Anna", token)
        assert [value for value in names if value in written] == []


@pytest.mark.parametrize("call", PeopleCall)
def test_a_people_call_while_the_database_is_unreachable_answers_503_with_retry_after_and_changes_nothing(
    serving, database_url, relay_in_front_of, call
):
    relay = relay_in_front_of(database_url)
    with serving(served_database=relay.url) as skat:
        seed_people(skat.engine)
        with skat.stores.transaction() as entry:
            account = entry.accounts.get(ANNA)
        signed_in_member(skat.stores, installed_web_auth_config(skat.client.app), account=account)
        token = bearer(skat.issuer.people_token())
        before = every_row(skat.engine)
        relay.sever()

        answer = call.request(skat.client, ANNA, token)

        relay.forward()
        assert (answer.status_code, "retry-after" in answer.headers) == (HTTPStatus.SERVICE_UNAVAILABLE, True)
        assert every_row(skat.engine) == before


def test_an_erasure_answers_the_counts_ends_her_session_and_a_second_call_answers_zeros(serving):
    with serving() as skat:
        seed_people(skat.engine)
        with skat.stores.transaction() as entry:
            account = entry.accounts.get(ANNA)
        session = signed_in_member(skat.stores, installed_web_auth_config(skat.client.app), account=account).session
        token = bearer(skat.issuer.people_token())

        erased = PeopleCall.ERASURE.request(skat.client, ANNA, token)
        again = PeopleCall.ERASURE.request(skat.client, ANNA, token)

        counted, zeros = erased.json(), again.json()
        assert (erased.status_code, counted["subject"], counted["dry_run"]) == (HTTPStatus.OK, ANNA, False)
        assert {(each["kind"], each["count"]) for each in counted["kinds"]} >= {("session", 1), ("receipt", 3)}
        assert {"kind": "table", "count": 3, "action": "redact"} in counted["affects_others"]
        assert again.status_code == HTTPStatus.OK
        assert ({each["count"] for each in zeros["kinds"]}, zeros["affects_others"]) == ({0}, [])
        still = skat.client.get(ACCOUNT_PATH, headers={**FETCH, "cookie": session.cookie_header})
        assert (still.status_code, ANNA in skat.account_ids()) == (HTTPStatus.UNAUTHORIZED, False)


@pytest.mark.parametrize(
    ("fails", "status"),
    [
        pytest.param(False, HTTPStatus.OK, id="an erasure"),
        pytest.param(True, HTTPStatus.INTERNAL_SERVER_ERROR, id="one the database fails in the middle"),
    ],
)
def test_no_log_line_of_an_erasure_names_the_subject_a_name_the_caller_or_the_token(serving, fails, status):
    with serving() as skat:
        seed_people(skat.engine)
        if fails:
            refuse_deleting_receipts(skat.engine)
        token = skat.issuer.people_token()

        with logline.testing.captured("skat") as logs:
            answer = PeopleCall.ERASURE.request(skat.client, ANNA, bearer(token))

        written = json.dumps(logs.all())
        names = (ANNA, PEOPLE_CALLER_SUBJECT, "Anna", token)
        assert (answer.status_code, [value for value in names if value in written]) == (status, [])


def test_the_others_open_page_at_her_table_shows_her_chair_free(listening):
    seed_people(listening.engine)

    with listening.table_page(BENEDIKT, RUNNING) as events:
        assert "Anna" in next(events)

        assert listening.erase(ANNA) == HTTPStatus.OK

        assert any("Anna" not in event for event in events)


def test_an_open_page_at_a_finished_series_with_only_her_game_shows_the_seat_without_a_name(listening):
    seed_people(listening.engine)
    with PostgresTableTransactions(listening.engine).begin() as transaction:
        store_record(transaction, a_table_holding_only_a_game_of_hers(series=Series(3, 3)), played_at=AT)

    with listening.table_page(BENEDIKT, HERS_ONLY) as events:
        assert "Anna" in next(events)

        assert listening.erase(ANNA) == HTTPStatus.OK

        assert any("Anna" not in event for event in events)


def test_a_page_listing_a_table_she_opened_shows_it_without_her_name(listening):
    seed_people(listening.engine)
    opened = a_table(table_id=TableId(TITLED), version=2, chairs=chairs_of((1, Actor(BENEDIKT, "Benedikt"))))
    with PostgresTableTransactions(listening.engine).begin() as transaction:
        store_record(transaction, opened, opener="Anna")

    def title_of(event: str) -> str | None:
        return next(table["title_name"] for table in json.loads(event)["tables"] if table["id"] == TITLED)

    with listening.page(BENEDIKT, LOBBY_EVENTS_PATH, "mine") as events:
        assert title_of(next(events)) == "Anna"

        assert listening.erase(ANNA) == HTTPStatus.OK

        assert any(title_of(event) is None for event in events)


def test_an_agent_seated_beside_her_is_told(listening):
    seed_people(listening.engine)
    agent = ListeningAgent(listening, BENEDIKT, "Nova", NOVA)
    try:
        chairs = chairs_of((1, Actor(ANNA, "Anna")), (3, Actor(BENEDIKT, "Benedikt")))
        nova = Chair(2, Occupant(NOVA, "Nova", OccupantKind.AGENT, BENEDIKT))
        beside = a_table(table_id=TableId(TITLED), version=2, chairs=(chairs[0], nova, chairs[2]))
        with PostgresTableTransactions(listening.engine).begin() as transaction:
            store_record(transaction, beside)
        assert agent.woken_within(STARTED_WITHIN_SECONDS)

        assert listening.erase(ANNA) == HTTPStatus.OK

        assert agent.woken_within(STARTED_WITHIN_SECONDS)
    finally:
        agent.close()


def test_an_agent_she_invited_that_sits_nowhere_is_told_and_its_invitation_is_gone(listening):
    seed_people(listening.engine)
    expires_at = datetime.now(UTC) + timedelta(hours=1)
    invitation = open_invitation(TableId(OPENED), "invitation-to-nova", expires_at, BENEDIKT, ANNA)
    with PostgresTableTransactions(listening.engine).begin() as transaction:
        transaction.save_book_entry(TableId(OPENED), NOVA, BookEntry(epoch=1, invitation=invitation))
    agent = ListeningAgent(listening, BENEDIKT, "Nova", NOVA)
    try:
        assert [standing.state for standing in agent.standings()] == [StandingState.INVITED]
        # The listen itself counts as a wake, which is spent before the erasure.
        assert agent.woken_within(STARTED_WITHIN_SECONDS)

        assert listening.erase(ANNA) == HTTPStatus.OK

        assert agent.woken_within(STARTED_WITHIN_SECONDS)
        assert agent.standings() == ()
    finally:
        agent.close()


def test_a_table_where_only_her_agent_sat_starts_its_empty_wait_at_the_erasure(listening):
    agent = ListeningAgent(listening, ANNA, "Nova", NOVA)
    try:
        # The agent's lease runs before its table is stored, so no lease's start notes who is at that table.
        assert agent.standings() == ()
        nova = Chair(2, Occupant(NOVA, "Nova", OccupantKind.AGENT, ANNA))
        alone = a_table(table_id=TableId(TITLED), version=2, chairs=(Chair(1, None), nova, Chair(3, None)))
        with PostgresTableTransactions(listening.engine).begin() as transaction:
            store_record(transaction, alone)

        assert listening.erase(ANNA) == HTTPStatus.OK

        poll_until(
            lambda: table_value(listening.engine, tables.c.empty_since, TITLED),
            within=STARTED_WITHIN_SECONDS,
            what="the empty table's wait",
        )
    finally:
        agent.close()


@pytest.mark.parametrize(
    "people",
    [
        pytest.param({}, id="neither setting"),
        pytest.param({"REALM_ADMIN_GROUP": "", "REALM_PEOPLE_CLIENT_ID": ""}, id="both empty"),
        pytest.param({"REALM_ADMIN_GROUP": ADMIN_GROUP}, id="the admin group alone"),
    ],
)
@pytest.mark.parametrize("call", PeopleCall)
def test_without_the_people_client_a_people_address_answers_as_an_unknown_one_does(serving, people, call):
    with serving(people) as skat:
        token = bearer(skat.issuer.people_token())
        method, _ = call.value

        answer = call.request(skat.client, UNKNOWN_SUBJECT, token)

        unknown = skat.client.request(method, "/api/admin/unknown-address", headers=token)
        assert (answer.status_code, answer.content) == (unknown.status_code, unknown.content)


def test_no_log_line_of_a_people_call_names_the_subject_the_caller_or_the_token(serving):
    with serving() as skat:
        subject = skat.signed_in_admin().account.id
        tokens = [
            skat.issuer.people_token(),
            skat.issuer.people_token(groups=[LOGIN_GROUP]),
            skat.issuer.people_token(azp=MCP_CLIENT_ID),
        ]

        with logline.testing.captured("skat") as logs:
            for call in PeopleCall:
                for token in tokens:
                    call.request(skat.client, subject, bearer(token))

        written = json.dumps(logs.all())
        assert len(logs.request_lines()) == len(PeopleCall) * len(tokens)
        assert [secret for secret in (subject, PEOPLE_CALLER_SUBJECT, *tokens) if secret in written] == []


def test_the_mcp_endpoint_takes_an_agents_token_and_not_the_people_clients_and_the_people_routes_the_other_way(serving):
    with serving() as skat:
        agent_token = skat.issuer.agent_token("agent-subject")

        at_mcp = [skat.at_mcp(agent_token), skat.at_mcp(skat.issuer.people_token())]
        at_people = [call.request(skat.client, UNKNOWN_SUBJECT, bearer(agent_token)).status_code for call in PeopleCall]

        assert at_mcp == [HTTPStatus.OK, HTTPStatus.UNAUTHORIZED]
        assert at_people == [HTTPStatus.UNAUTHORIZED] * len(PeopleCall)
