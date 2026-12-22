"""The framed page's own bar: it drops at the call's first valid hello and stays for a call that never greets."""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.call_frame import (
    BAD_MESSAGES,
    CALL_ORIGIN,
    FRAME,
    THREE_CHAIRS,
    in_a_call_that_sent_a_bad_message,
    in_the_greeting_call,
    new_table,
    serve_on_the_frame_site,
    table_url,
    wait_for_ready,
)
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.tables import SIT_DOWN, chair_of, chairs_of, plate_of, sit_in

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from playwright.sync_api import Page

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

SEAT_FREE = text(SOURCE_LANGUAGE, "table.seatFree")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")


@pytest.fixture(scope="module")
def framing_server(e2e_server: RunningServer, tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    yield from serve_on_the_frame_site(e2e_server, tmp_path_factory.mktemp("call-bar"), call_origin=CALL_ORIGIN)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_valid_hello_drops_the_bar_and_the_table_plays_on(
    open_person: Callable[..., Page],
    browser_coverage: BrowserCoverage,
    framing_server: RunningServer,
    form_factor: dict[str, Any],
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server, **form_factor)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path), greets=True):
        table = visitor.frame_locator(FRAME)

        expect(chairs_of(table)).to_have_count(THREE_CHAIRS)
        expect(table.get_by_role("banner")).to_have_count(0)


def test_a_call_that_never_greets_leaves_the_bar(
    open_person: Callable[..., Page], browser_coverage: BrowserCoverage, framing_server: RunningServer
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path)):
        wait_for_ready(visitor)
        table = visitor.frame_locator(FRAME)

        expect(chairs_of(table)).to_have_count(THREE_CHAIRS)
        expect(table.get_by_role("banner")).to_be_visible()


@pytest.mark.parametrize(("sender", "data"), BAD_MESSAGES)
def test_a_message_that_fails_a_check_leaves_the_bar_until_the_valid_hello_comes(
    open_person: Callable[..., Page],
    browser_coverage: BrowserCoverage,
    framing_server: RunningServer,
    sender: str,
    data: Any,
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    with in_a_call_that_sent_a_bad_message(visitor, browser_coverage, framing_server, path, sender, data):
        table = visitor.frame_locator(FRAME)
        expect(table.get_by_role("banner")).to_be_visible()
        visitor.evaluate("greet()")

        expect(table.get_by_role("banner")).to_have_count(0)


@pytest.mark.parametrize("reduced_motion", ["no-preference", "reduce"])
def test_a_tap_at_the_moment_the_bar_drops_seats_nobody_and_a_tap_after_it_seats_the_visitor(
    open_person: Callable[..., Page],
    browser_coverage: BrowserCoverage,
    framing_server: RunningServer,
    reduced_motion: str,
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server, username="ben", reduced_motion=reduced_motion)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path)):
        visitor.evaluate(
            "document.getElementById('stage').style.cssText = 'position:fixed;inset:0;width:100%;height:100%;border:0'"
        )
        wait_for_ready(visitor)
        table = visitor.frame_locator(FRAME)
        expect(table.get_by_role("button", name=SIT_DOWN)).to_have_count(THREE_CHAIRS - 1)

        visitor.evaluate("greet()")
        expect(table.get_by_role("banner")).to_have_count(0)
        box = chair_of(table, 2).get_by_role("button", name=SIT_DOWN).bounding_box()
        assert box is not None
        visitor.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        sit_in(table, 3)

        expect(plate_of(table, 3)).to_have_text(YOU)
        expect(plate_of(table, 2)).to_have_text(SEAT_FREE)


def test_a_reloaded_frame_drops_its_bar_again(
    open_person: Callable[..., Page], browser_coverage: BrowserCoverage, framing_server: RunningServer
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    with in_the_greeting_call(
        visitor, browser_coverage, framing_server, table_url(framing_server, path), greets=True
    ) as skat:
        table = visitor.frame_locator(FRAME)
        wait_for_ready(visitor)
        expect(chairs_of(table)).to_have_count(THREE_CHAIRS)
        expect(table.get_by_role("banner")).to_have_count(0)

        skat.evaluate("location.reload()")
        wait_for_ready(visitor, readies=2)

        expect(chairs_of(table)).to_have_count(THREE_CHAIRS)
        expect(table.get_by_role("banner")).to_have_count(0)


@pytest.mark.parametrize("search", ["", "?mode=call"], ids=["without-the-marker", "with-the-marker"])
def test_a_top_level_table_page_keeps_its_bar(
    open_person: Callable[..., Page], framing_server: RunningServer, search: str
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    visitor.goto(f"{framing_server.base_url}{path}{search}")

    expect(chairs_of(visitor)).to_have_count(THREE_CHAIRS)
    expect(visitor.get_by_role("banner")).to_be_visible()
