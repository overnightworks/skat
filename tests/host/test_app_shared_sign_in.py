"""Two apps on one database share what signing in writes: a person's session and an agent's account. A release reads
what the one before it wrote.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import pytest
from agents.mcp_wire import MCP_ENDPOINT_PATH
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from webauth.config import installed_web_auth_config
from webauth.ports import AccountKind
from webauth.postgres import stored_key
from webauth.testing import session_cookies

from skat.host.app import create_app
from skat.store.migrate import create_store_engine, migrate
from skat.store.schema import accounts
from skat.store.sign_in import PostgresSignInStores
from skat.web.constants import ACCOUNT_PATH, AUTH_CALLBACK_PATH, AUTH_START_PATH, SIGN_IN_PATHS
from skat.web.sign_in import LoggingAuditSink
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import in_memory_tables
from tests.support.in_memory_stores import single_pod
from tests.support.migrations import upgrade_to
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.sign_in_settings import LOGIN_GROUP, TEST_PUBLIC_ORIGIN
from tests.support.skat_issuer import SkatIssuer
from tests.web.support.skat import mcp_message

pytestmark = pytest.mark.integration

FETCH = {"accept": "application/json"}
FORM_POST = {"content-type": "application/x-www-form-urlencoded"}
AGENT_SUBJECT = "agent-subject-shared"
AGENT_TOKEN_HEADERS = {"accept": "application/json, text/event-stream"}


@dataclass(frozen=True)
class App:
    client: TestClient

    def as_cookie_of(self, browser: TestClient) -> dict[str, str]:
        return {"cookie": "; ".join(f"{name}={value}" for name, value in browser.cookies.items())}

    def account_name(self, cookie: dict[str, str]):
        return self.client.get(ACCOUNT_PATH, headers={**FETCH, **cookie})


@dataclass(frozen=True)
class TwoApps:
    first: App
    second: App
    issuer: SkatIssuer
    engine: object

    def signed_in_on_the_first(self, *, subject: str, username: str) -> dict[str, str]:
        """A browser's sign-in through the issuer on the first app; the cookie header it then sends to any app."""
        browser = TestClient(self.first.client.app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False)
        start = browser.get(AUTH_START_PATH)
        query = self.issuer.authorize(
            start.headers["location"], subject=subject, claims=self.issuer.sign_in_claims(username, [LOGIN_GROUP])
        )
        browser.get(f"{AUTH_CALLBACK_PATH}?{query}")
        return self.first.as_cookie_of(browser)

    def account_count(self) -> int:
        with self.engine.connect() as connection:
            return connection.execute(select(func.count()).select_from(accounts)).scalar_one()


def app_on_the_database(sign_in, issuer, engine) -> App:
    app = create_app(
        sign_in.settings,
        page_build=FIXTURE_DIRECTORY,
        tables=in_memory_tables(),
        rule_sets=in_memory_rule_sets(),
        stores=PostgresSignInStores(engine, audit=LoggingAuditSink()),
        issuer_calls=issuer.calls,
        **single_pod(),
    )
    return App(TestClient(app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False))


@pytest.fixture
def apps(sign_in_settings, database_url):
    sign_in = sign_in_settings()
    issuer = SkatIssuer(sign_in)
    engine = create_store_engine(database_url)
    first, second = app_on_the_database(sign_in, issuer, engine), app_on_the_database(sign_in, issuer, engine)
    with first.client, second.client:
        yield TwoApps(first, second, issuer, engine)
    engine.dispose()


class TestASignInOnOneApp:
    def test_is_admitted_by_the_other_app_as_the_same_account(self, apps):
        cookie = apps.signed_in_on_the_first(subject="subject-anna", username="anna")

        on_the_first, on_the_second = apps.first.account_name(cookie), apps.second.account_name(cookie)

        assert (on_the_first.status_code, on_the_second.status_code) == (200, 200)
        assert (on_the_first.json(), on_the_second.json()) == ({"name": "anna"}, {"name": "anna"})
        assert apps.account_count() == 1

    def test_ends_on_both_apps_with_the_issuers_back_channel_logout_sent_to_one(self, apps):
        phone = apps.signed_in_on_the_first(subject="subject-anna", username="anna")
        laptop = apps.signed_in_on_the_first(subject="subject-anna", username="anna")
        bystander = apps.signed_in_on_the_first(subject="subject-ben", username="ben")
        body = urlencode({"logout_token": apps.issuer.logout_token("subject-anna")}).encode()

        ended = apps.first.client.post(
            f"http://skat:8080{SIGN_IN_PATHS.backchannel_logout_path}",
            content=body,
            headers={**FORM_POST, "host": "skat:8080"},
        )

        assert ended.status_code == 200
        refused = [apps.second.account_name(cookie).status_code for cookie in (phone, laptop)]
        assert (refused, apps.second.account_name(bystander).status_code) == ([401, 401], 200)


class TestAnAgentsTokenOnOneApp:
    def call(self, app, apps):
        headers, body = mcp_message("tools/list")
        token = apps.issuer.agent_token(AGENT_SUBJECT)
        return app.client.post(
            MCP_ENDPOINT_PATH,
            json=body,
            headers={"authorization": f"Bearer {token}", **AGENT_TOKEN_HEADERS, **headers},
        )

    def test_that_registers_the_agent_on_its_first_call_is_admitted_by_the_other_app_on_the_same_account(self, apps):
        answers = [self.call(apps.first, apps).status_code, self.call(apps.second, apps).status_code]

        with apps.engine.connect() as connection:
            stored = connection.execute(select(accounts.c.id, accounts.c.kind)).all()
        assert (answers, [(row.id, row.kind) for row in stored]) == (
            [200, 200],
            [(AGENT_SUBJECT, AccountKind.AGENT.value)],
        )


class TestASessionWrittenByTheReleaseBefore:
    def test_at_revision_0076_is_admitted_after_the_migration(self, sign_in_settings, unmigrated_database_url):
        sign_in = sign_in_settings()
        engine = create_store_engine(unmigrated_database_url)
        upgrade_to(engine, "0076")
        session_id = "a-session-of-the-release-before"
        now = datetime.now(UTC)
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO accounts (id, username, role, kind) VALUES ('subject-anna', 'anna', 'user', :kind)"),
                {"kind": AccountKind.PERSON.value},
            )
            connection.execute(
                text(
                    "INSERT INTO sessions"
                    " (id_hash, account_id, created_at, expires_at, refresh_token, id_token, account_language)"
                    " VALUES (:id_hash, 'subject-anna', :created_at, :expires_at, NULL, NULL, NULL)"
                ),
                {"id_hash": stored_key(session_id), "created_at": now, "expires_at": now + timedelta(hours=1)},
            )

        migrate(engine)

        app = app_on_the_database(sign_in, SkatIssuer(sign_in), engine)
        with app.client:
            cookies = session_cookies(session_id, installed_web_auth_config(app.client.app))
            answered = app.account_name({"cookie": "; ".join(f"{name}={value}" for name, value in cookies.items())})
        engine.dispose()
        assert (answered.status_code, answered.json()) == (200, {"name": "anna"})
