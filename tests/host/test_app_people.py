"""The way into Skat's people routes, over the app `skat serve` builds on its Postgres, its Redis and the test
issuer.
"""

import io
import json
import time
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from http import HTTPStatus
from typing import TYPE_CHECKING

import logline.testing
import pytest
from agents.mcp_wire import MCP_ENDPOINT_PATH
from fastapi.testclient import TestClient
from sqlalchemy import select
from webauth.admission import AppRole
from webauth.config import installed_web_auth_config
from webauth.people import PEOPLE_PATH_PREFIX
from webauth.ports import AccountKind

from skat.host.main import main
from skat.store.migrate import create_store_engine
from skat.store.schema import accounts
from skat.store.sign_in import PostgresSignInStores
from skat.web.constants import ACCOUNT_PATH
from skat.web.sign_in import LoggingAuditSink
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.pods import without_password
from tests.support.seeded_people import ANNA, ANNAS_PUSH_ADDRESS, seed_people
from tests.support.sign_in_settings import (
    ADMIN_GROUP,
    LOGIN_GROUP,
    MCP_CLIENT_ID,
    PEOPLE_ENVIRONMENT,
    TEST_PUBLIC_ORIGIN,
)
from tests.support.signed_in import signed_in_member
from tests.support.skat_issuer import PEOPLE_CALLER_SUBJECT, SkatIssuer
from tests.web.support.skat import mcp_message

if TYPE_CHECKING:
    from sqlalchemy import Engine

    from tests.support.sign_in_settings import SignInSettings
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.integration

UNKNOWN_SUBJECT = "subject-nobody-has-signed-in-as"
FETCH = {"accept": "application/json"}


class PeopleCall(Enum):
    EXPORT = ("GET", "{subject}/export")
    DRY_RUN = ("DELETE", "{subject}?dry_run=true")
    ERASURE = ("DELETE", "{subject}")

    def request(self, client: TestClient, subject: str, headers: dict[str, str]):
        method, path = self.value
        return client.request(method, PEOPLE_PATH_PREFIX + path.format(subject=subject), headers=headers)


# What an admitted call answers: the export is built and the dry run counts, the erasure fails before anything changes.
ADMITTED_ANSWERS = {
    PeopleCall.EXPORT: HTTPStatus.OK,
    PeopleCall.DRY_RUN: HTTPStatus.OK,
    PeopleCall.ERASURE: HTTPStatus.INTERNAL_SERVER_ERROR,
}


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
def serving(sign_in_settings, database_url, redis_url, monkeypatch):
    """`skat serve` on this test's database and Redis, with the `people` keys the platform would hand."""

    @contextmanager
    def serve(people=PEOPLE_ENVIRONMENT, served_database=database_url):
        sign_in = sign_in_settings(database_url=without_password(served_database), redis_url=redis_url)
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
            engine = create_store_engine(database_url)
            with TestClient(
                app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False, raise_server_exceptions=False
            ) as client:
                stores = PostgresSignInStores(engine, audit=LoggingAuditSink())
                yield ServedSkat(client, sign_in, issuer, stores, engine)
            engine.dispose()

    return serve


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


def test_an_admitted_call_changes_nothing_and_the_persons_session_still_admits_her(serving):
    with serving() as skat:
        person = skat.signed_in_admin()
        token = bearer(skat.issuer.people_token())

        answers = [call.request(skat.client, person.account.id, token).status_code for call in PeopleCall]

        still = skat.client.get(ACCOUNT_PATH, headers={**FETCH, "cookie": person.session.cookie_header})
        assert answers == [ADMITTED_ANSWERS[call] for call in PeopleCall]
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


@pytest.mark.parametrize("call", [PeopleCall.EXPORT, PeopleCall.DRY_RUN])
def test_a_read_of_a_person_while_the_database_is_unreachable_answers_503_with_retry_after(
    serving, database_url, relay_in_front_of, call
):
    relay = relay_in_front_of(database_url)
    with serving(served_database=relay.url) as skat:
        token = bearer(skat.issuer.people_token())
        relay.sever()

        answer = call.request(skat.client, UNKNOWN_SUBJECT, token)

        assert (answer.status_code, "retry-after" in answer.headers) == (HTTPStatus.SERVICE_UNAVAILABLE, True)
        relay.forward()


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
