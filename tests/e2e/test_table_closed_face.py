"""The face of a table that ended without a game or is gone, and the page's line while its stream is lost."""

import json
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, Route, expect
from sqlalchemy import delete

from skat.store.schema import metadata, tables
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLE_PAGE_PREFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import LEGAL_LINKS, NEW_TABLE_BUTTON, record_page_errors
from tests.e2e.support.page_states import not_found_heading
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.server import EMPTY_TABLE_SECONDS
from tests.e2e.support.table_menu import ACCOUNT
from tests.e2e.support.tables import (
    click_new_table,
    events_requests_of,
    expect_the_table_shown,
    open_new_table,
    table_id_of,
    wait_for_table_end,
    watchers_of,
)
from tests.support.signed_in import new_account, seed_member

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

ENDS_WITHIN_SECONDS = EMPTY_TABLE_SECONDS + 20
# The wait of a browser's stream before it asks again, with room to spare.
RECONNECT_WINDOW_MILLISECONDS = 6_000
CLOSED_HEADING = text(SOURCE_LANGUAGE, "closed.emptySeconds", count=EMPTY_TABLE_SECONDS)
MENU = text(SOURCE_LANGUAGE, "table.menu")
LEGAL_NAMES = [text(SOURCE_LANGUAGE, key) for key in LEGAL_LINKS]
TOO_MANY_STREAMS = text(SOURCE_LANGUAGE, "table.tooManyStreams")
UNKNOWN_ID = "0" * 32
ALMOST_WHOLE = 0.95
VERY_SHORT_SCREEN = {"viewport": {"width": 360, "height": 260}, "is_mobile": True, "has_touch": True}
LOAD_FAILED = text(SOURCE_LANGUAGE, "table.loadFailed")
LOAD_FAILED_HINT = text(SOURCE_LANGUAGE, "table.loadFailedHint")
LOBBY = text(SOURCE_LANGUAGE, "table.lobby")


@pytest.fixture(scope="module")
def e2e_server(empty_table_server: RunningServer) -> RunningServer:
    return empty_table_server


@pytest.fixture(scope="module")
def ended_table_path(e2e_server: RunningServer) -> str:
    """The link of a table nobody ever watched, which ended after the wait."""
    member = seed_member(
        e2e_server.stores, e2e_server.config, account=new_account(e2e_server.stores, e2e_server.config)
    )
    created = json.loads(
        RawSession(e2e_server, member).post(TABLES_PATH, {"command_id": "closed-create-0001", "series_length": 36})
    )
    wait_for_table_end(e2e_server, created["id"], ENDS_WITHIN_SECONDS)
    return f"{TABLE_PAGE_PREFIX}{created['id']}"


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_old_link_of_an_ended_table_shows_the_wait_and_a_menu_of_the_account_alone_and_opens_no_seat_or_stream(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    ended_table_path: str,
    form_factor: dict[str, Any],
) -> None:
    person = record_page_errors(open_person(username="anna", **form_factor), page_errors)
    requests = events_requests_of(person)

    person.goto(f"{e2e_server.base_url}{ended_table_path}")

    expect(person.get_by_role("heading", name=CLOSED_HEADING)).to_be_visible()
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    for absent in (
        text(SOURCE_LANGUAGE, "table.sitDown"),
        text(SOURCE_LANGUAGE, "table.reconnecting"),
    ):
        expect(person.get_by_text(absent)).to_be_hidden()
    expect(watchers_of(person)).to_have_count(0)
    for legal in LEGAL_NAMES:
        expect(person.get_by_role("link", name=legal, exact=True)).to_have_count(0)
    person.get_by_role("button", name=MENU, exact=True).click()
    menu = person.get_by_role("dialog", name=MENU, exact=True)
    expect(menu.get_by_role("button")).to_have_count(1)
    menu.get_by_role("button", name=ACCOUNT, exact=True).click()
    account = person.get_by_role("dialog", name=ACCOUNT, exact=True)
    for legal in LEGAL_NAMES:
        expect(account.get_by_role("link", name=legal, exact=True)).to_be_visible()
    assert requests == []


def test_a_page_whose_stream_arrives_after_the_wait_shows_the_closed_face_and_asks_for_no_stream_again(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    person = record_page_errors(open_person(username="anna", **PHONE), page_errors)
    held: list[Route] = []
    wait_is_up: list[bool] = []

    def hold_the_stream_until_the_wait_is_up(route: Route) -> None:
        if wait_is_up:
            route.continue_()
        else:
            held.append(route)

    requests = events_requests_of(person)
    person.route(f"**{TABLES_PATH}/*{TABLE_EVENTS_SUFFIX}", hold_the_stream_until_the_wait_is_up)
    path = open_new_table(person, e2e_server)
    expect_the_table_shown(person)
    wait_for_table_end(e2e_server, table_id_of(path), ENDS_WITHIN_SECONDS)
    wait_is_up.append(True)

    for route in held:
        route.continue_()

    expect(person.get_by_role("heading", name=CLOSED_HEADING)).to_be_visible()
    expect(person.get_by_text(text(SOURCE_LANGUAGE, "table.reconnecting"))).to_be_hidden()
    person.wait_for_timeout(RECONNECT_WINDOW_MILLISECONDS)
    assert len(requests) == 1


def test_a_new_table_opens_from_the_closed_face(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], ended_table_path: str
) -> None:
    person = record_page_errors(open_person(username="anna", **PHONE), page_errors)
    person.goto(f"{e2e_server.base_url}{ended_table_path}")

    click_new_table(person)

    expect(person.get_by_text(text(SOURCE_LANGUAGE, "table.waitingForPlayers"))).to_be_visible()
    assert urlsplit(person.url).path != ended_table_path


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_link_whose_table_is_gone_says_so_and_offers_a_new_table(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    # The 404 the browser logs for the table request is the console error, so only script errors are recorded.
    person = record_page_errors(open_person(username="anna", **form_factor), page_errors, console=False)

    person.goto(f"{e2e_server.base_url}{TABLE_PAGE_PREFIX}{UNKNOWN_ID}")

    expect(not_found_heading(person)).to_be_visible()
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()


@pytest.mark.parametrize("state", ["unknown table", "ended table", "failed load"])
def test_the_page_states_keep_their_sentence_and_the_way_on_in_reach_on_a_very_short_screen(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    ended_table_path: str,
    state: str,
) -> None:
    # The 404 and the 500 the browser logs for the table request are console errors, so only script errors are recorded.
    person = record_page_errors(open_person(username="anna", **VERY_SHORT_SCREEN), page_errors, console=False)
    path = f"{TABLE_PAGE_PREFIX}{UNKNOWN_ID}" if state == "unknown table" else ended_table_path
    if state == "failed load":
        person.route(
            f"**{TABLES_PATH}/*", lambda route: route.fulfill(status=HTTPStatus.INTERNAL_SERVER_ERROR, body="{}")
        )
    sentence = {
        "unknown table": not_found_heading(person),
        "ended table": person.get_by_role("heading", name=CLOSED_HEADING),
        "failed load": person.get_by_role("heading", name=LOAD_FAILED),
    }[state]

    person.goto(f"{e2e_server.base_url}{path}")

    reached = [sentence]
    if state == "failed load":
        reached.append(person.get_by_text(LOAD_FAILED_HINT, exact=True))
    else:
        reached.append(person.get_by_role("button", name=NEW_TABLE_BUTTON))
    for place in reached:
        place.scroll_into_view_if_needed()
        expect(place).to_be_in_viewport(ratio=ALMOST_WHOLE)
    expect(person.get_by_role("link", name=LOBBY)).to_be_in_viewport()


def forget_table(server: RunningServer, table_id: str) -> None:
    """Removes the table and everything stored for it, the way the server's own forgetting of an old table does."""
    with server.engine.begin() as connection:
        for stored in reversed(metadata.sorted_tables):
            if stored is not tables and "table_id" in stored.c:
                connection.execute(delete(stored).where(stored.c.table_id == table_id))
        connection.execute(delete(tables).where(tables.c.id == table_id))


def test_a_page_whose_table_is_forgotten_while_it_watches_learns_it_from_its_failed_stream_and_shows_it_gone(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    expected_request_failures: list[str],
) -> None:
    expected_request_failures.append(f"{e2e_server.base_url}{TABLES_PATH}/")
    # The 404s the browser logs for the stream and its probe are the console errors, so only script errors are recorded.
    person = record_page_errors(open_person(username="anna", **PHONE), page_errors, console=False)
    held: list[Route] = []
    forgotten = False

    def hold_the_stream(route: Route) -> None:
        if route.request.resource_type != "eventsource":
            route.continue_()
        elif forgotten:
            route.abort()
        else:
            held.append(route)

    person.route(f"**{TABLES_PATH}/*{TABLE_EVENTS_SUFFIX}", hold_the_stream)
    path = open_new_table(person, e2e_server)
    expect_the_table_shown(person)
    forget_table(e2e_server, table_id_of(path))
    # The page opens its stream when it likes: one opened from here on is cut at once, one already held is cut now.
    forgotten = True
    for route in held:
        route.abort()

    expect(not_found_heading(person)).to_be_visible()
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    expect(person.get_by_text(text(SOURCE_LANGUAGE, "table.reconnecting"))).to_be_hidden()


def test_a_page_whose_account_holds_as_many_streams_as_it_may_says_so_and_keeps_the_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    expected_request_failures: list[str],
) -> None:
    expected_request_failures.append(f"{e2e_server.base_url}{TABLES_PATH}/")
    # The 429s the browser logs for the stream and its probe are the console errors, so only script errors are recorded.
    person = record_page_errors(open_person(username="anna", **PHONE), page_errors, console=False)
    held: list[Route] = []

    def hold_the_stream(route: Route) -> None:
        if route.request.resource_type == "eventsource":
            held.append(route)
        else:
            route.continue_()

    events = f"**{TABLES_PATH}/*{TABLE_EVENTS_SUFFIX}"
    person.route(events, hold_the_stream)
    open_new_table(person, e2e_server)
    expect_the_table_shown(person)
    person.route(events, lambda route: route.fulfill(status=HTTPStatus.TOO_MANY_REQUESTS))

    for route in held:
        route.abort()

    expect(person.get_by_text(TOO_MANY_STREAMS)).to_be_visible()
    expect_the_table_shown(person)
