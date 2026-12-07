from dataclasses import replace
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import Page, expect

from skat.web.constants import AUTH_CALLBACK_PATH, AUTH_START_PATH, LOGIN_PATH, RETURN_PATH_QUERY_NAME
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import NEW_TABLE_BUTTON, go_to_the_issuer, record_page_errors, sign_in_at_issuer
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.people import FORM_FACTORS
from tests.e2e.support.server import LOOPBACK_HOST
from tests.support.sign_in_settings import TEST_ISSUER, TEST_REALM
from tests.support.signed_in import signed_in_member

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

ACCOUNT = text(SOURCE_LANGUAGE, "account.title")
# The expired session ended this long before the test, as one left over from an earlier visit.
EXPIRED_SECONDS_AGO = 60


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_a_member_signs_in_at_the_issuer_and_reaches_the_start_page(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    person = record_page_errors(open_person(signed_in=False, **form_factor), page_errors)
    sign_in_at_issuer(person, e2e_server, username="anna")

    person.goto(f"{e2e_server.base_url}/")

    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    expect(person.get_by_role("button", name=ACCOUNT, exact=True)).to_be_visible()
    assert any(cookie["name"] == e2e_server.config.session_cookie_name for cookie in person.context.cookies())


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_a_member_the_group_does_not_admit_sees_the_refusal_and_no_start_page(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    person = record_page_errors(open_person(signed_in=False, **form_factor), page_errors)
    sign_in_at_issuer(person, e2e_server, username="ben", groups=["/apps/other"])

    person.goto(f"{e2e_server.base_url}/")

    expect(person.get_by_role("button", name=kit_text("signIn.logOut"))).to_be_visible()
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_have_count(0)
    expect(person.get_by_role("button", name=ACCOUNT, exact=True)).to_have_count(0)
    assert not any(cookie["name"] == e2e_server.config.session_cookie_name for cookie in person.context.cookies())


@pytest.mark.parametrize("path", ["/", "/anywhere", "/account"])
def test_a_visitor_without_a_session_goes_through_the_start_route_to_the_issuer_for_skats_client(
    open_person: Callable[..., Page],
    expected_request_failures: list[str],
    e2e_server: RunningServer,
    page_errors: list[str],
    path: str,
) -> None:
    expected_request_failures.append(TEST_ISSUER)
    person = record_page_errors(open_person(signed_in=False), page_errors)

    documents = go_to_the_issuer(person, f"{e2e_server.base_url}{path}")

    asked, login, start, issuer = documents
    assert [urlsplit(url).path for url in (asked, login, start)] == [path, LOGIN_PATH, AUTH_START_PATH]
    assert parse_qs(urlsplit(start).query) == {RETURN_PATH_QUERY_NAME: [path]}
    query = parse_qs(urlsplit(issuer).query)
    assert query["client_id"] == [TEST_REALM.client_id]
    assert query["redirect_uri"] == [f"{e2e_server.base_url}{AUTH_CALLBACK_PATH}"]


@pytest.mark.parametrize("session", ["forged", "expired"])
def test_a_forged_or_expired_session_cookie_is_treated_as_no_session(
    open_person: Callable[..., Page],
    expected_request_failures: list[str],
    e2e_server: RunningServer,
    page_errors: list[str],
    session: str,
) -> None:
    expected_request_failures.append(TEST_ISSUER)
    person = record_page_errors(open_person(signed_in=False), page_errors)
    if session == "expired":
        config = e2e_server.config
        lifetime_ago = config.wall_clock() - config.session_lifetime.idle_seconds - EXPIRED_SECONDS_AGO
        opened_back_then = replace(config, wall_clock=lambda: lifetime_ago)
        member = signed_in_member(e2e_server.stores, opened_back_then)
        # The browser drops a cookie whose expiry has passed, so it holds this one until a
        # lifetime from now: only the server's own expiry check can then refuse the session.
        still_held_until = int(config.wall_clock()) + config.session_lifetime.absolute_max_age_seconds
        cookies = [cookie | {"expires": still_held_until} for cookie in member.session.browser_cookies(LOOPBACK_HOST)]
    else:
        cookies = [
            {
                "name": e2e_server.config.session_cookie_name,
                "value": "forged",
                "domain": LOOPBACK_HOST,
                "path": "/",
                "secure": True,
            }
        ]
    person.context.add_cookies(cookies)

    documents = go_to_the_issuer(person, f"{e2e_server.base_url}/")

    assert documents[-1].startswith(TEST_ISSUER)
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_have_count(0)


def sign_in_through(person: Page, e2e_server: RunningServer, query: str, *, username: str) -> None:
    sign_in_at_issuer(person, e2e_server, username=username)
    person.goto(f"{e2e_server.base_url}{LOGIN_PATH}{query}")


@pytest.mark.parametrize(
    "next_value",
    [
        "https%3A%2F%2Fevil.example",
        "%2F%2Fevil.example",
        "%2F%5Cevil.example",
        "%252F%252Fevil.example",
        "%09%2F%2Fevil.example",
    ],
    ids=["absolute-url", "protocol-relative", "backslash", "double-encoded", "tab-before-slashes"],
)
def test_a_foreign_return_path_is_dropped_and_sign_in_ends_at_the_start_page(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], next_value: str
) -> None:
    person = record_page_errors(open_person(signed_in=False), page_errors)

    sign_in_through(person, e2e_server, f"?next={next_value}", username="anna")

    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    assert urlsplit(person.url)._replace(query="").geturl() == f"{e2e_server.base_url}/"
