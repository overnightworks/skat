from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.call_frame import (
    CALL_ORIGIN,
    FRAME,
    OTHER_HOST,
    OTHER_PORT,
    THREE_CHAIRS,
    in_the_greeting_call,
    messages_of_the_frame,
    new_table,
    serve_on_the_frame_site,
    table_url,
    wait_for_ready,
)
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.tables import chairs_of, table_id_of

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from playwright.sync_api import Page

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

SEAT_FREE = text(SOURCE_LANGUAGE, "table.seatFree")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")
OTHER_ORIGIN = f"https://{OTHER_HOST}:{OTHER_PORT}"
VALID_HELLO = {"v": 1, "type": "hello", "attachment": 1, "attempt": None}
LOG_IN = kit_text("signIn.logIn")
MEGABYTE = 1_000_000
RECORDED_READIES = 'window.messages.filter((message) => message?.type === "ready").length'


@pytest.fixture(scope="module")
def framing_server(e2e_server: RunningServer, tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    yield from serve_on_the_frame_site(e2e_server, tmp_path_factory.mktemp("call-greeting"), call_origin=CALL_ORIGIN)


def test_the_frame_posts_exactly_one_ready_naming_its_own_table_to_the_call_origin(
    open_person: Callable[..., Page], browser_coverage: BrowserCoverage, framing_server: RunningServer
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path)):
        wait_for_ready(visitor)
        expect(chairs_of(visitor.frame_locator(FRAME))).to_have_count(THREE_CHAIRS)

        assert messages_of_the_frame(visitor) == [{"v": 1, "type": "ready", "table": table_id_of(path)}]


def test_a_framed_table_page_without_the_marker_posts_nothing(
    open_person: Callable[..., Page], browser_coverage: BrowserCoverage, framing_server: RunningServer
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, f"{framing_server.base_url}{path}"):
        expect(chairs_of(visitor.frame_locator(FRAME))).to_have_count(THREE_CHAIRS)

        assert messages_of_the_frame(visitor) == []


def test_the_call_sign_in_face_posts_nothing(
    open_person: Callable[..., Page], browser_coverage: BrowserCoverage, framing_server: RunningServer
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server, signed_in=False)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path)):
        expect(visitor.frame_locator(FRAME).get_by_role("link", name=LOG_IN, exact=True)).to_be_visible()

        assert messages_of_the_frame(visitor) == []
