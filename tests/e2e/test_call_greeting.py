from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import expect

from skat.web.call import CALL_ORIGIN_PATH
from tests.e2e.support.call_frame import (
    BAD_MESSAGES,
    CALL_ORIGIN,
    FRAME,
    THREE_CHAIRS,
    TWO_FRAMES,
    in_a_call_that_sent_a_bad_message,
    in_the_greeting_call,
    messages_of_the_frame,
    new_table,
    serve_on_the_frame_site,
    table_url,
    wait_for_ready,
    wait_for_seats,
)
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.tables import chairs_of, table_id_of

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from typing import Any

    from playwright.sync_api import Page, Request

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

LOG_IN = kit_text("signIn.logIn")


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


@pytest.mark.parametrize(("sender", "data"), BAD_MESSAGES)
def test_a_message_that_fails_a_check_is_ignored_until_the_valid_hello_comes(
    open_person: Callable[..., Page],
    browser_coverage: BrowserCoverage,
    framing_server: RunningServer,
    sender: str,
    data: Any,
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)
    key_reads: list[Request] = []
    visitor.on("request", lambda sent: key_reads.append(sent) if sent.url.endswith("/person-keys") else None)

    with in_a_call_that_sent_a_bad_message(visitor, browser_coverage, framing_server, path, sender, data):
        # A greeting that counts is answered by a read of the chairs' keys at once, and the seats follow it.
        visitor.evaluate(TWO_FRAMES)
        assert key_reads == []
        assert [message for message in messages_of_the_frame(visitor) if message["type"] == "seats"] == []

        visitor.evaluate("greet()")

        wait_for_seats(visitor)


def test_a_reloaded_frame_greets_again(
    open_person: Callable[..., Page], browser_coverage: BrowserCoverage, framing_server: RunningServer
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path)) as skat:
        # A reload that cuts the first load short leaves no first ready, so only the second is ever recorded.
        wait_for_ready(visitor)

        skat.evaluate("location.reload()")
        wait_for_ready(visitor, readies=2)

        assert len([message for message in messages_of_the_frame(visitor) if message["type"] == "ready"]) == 2


@pytest.mark.parametrize("search", ["", "?mode=call"], ids=["without-the-marker", "with-the-marker"])
def test_a_top_level_table_page_posts_no_ready(
    open_person: Callable[..., Page], framing_server: RunningServer, search: str
) -> None:
    path = new_table(open_person, framing_server)
    visitor = open_person(server=framing_server)
    visitor.add_init_script("window.posted = []; window.postMessage = (...sent) => window.posted.push(sent)")
    origin_reads: list[Request] = []
    visitor.on("request", lambda sent: origin_reads.append(sent) if sent.url.endswith(CALL_ORIGIN_PATH) else None)

    visitor.goto(f"{framing_server.base_url}{path}{search}")

    expect(chairs_of(visitor)).to_have_count(THREE_CHAIRS)
    # A `ready` would follow the answer to a read of the call's origin, so none is due once every read is answered.
    for sent in origin_reads:
        answer = sent.response()
        assert answer is not None
        answer.finished()
    visitor.evaluate(TWO_FRAMES)
    assert visitor.evaluate("window.posted") == []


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
