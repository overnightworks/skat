"""What the tests of a shortening and of an open play read on the table page."""

from typing import TYPE_CHECKING, Literal

from playwright.sync_api import Locator, Page, Route, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.call_frame import assert_page_fits_its_width
from tests.e2e.support.deal import count_tags_of
from tests.e2e.support.declaring import button_of
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

COMMAND_FAILED = text(SOURCE_LANGUAGE, "table.commandFailed")
ACCEPT = text(SOURCE_LANGUAGE, "table.accept")
PLAY_ON = text(SOURCE_LANGUAGE, "table.playOn")
SAID_NO = text(SOURCE_LANGUAGE, "table.saidNo")
NO_ANSWER_YET = text(SOURCE_LANGUAGE, "table.noAnswerYet")
CARDS_AFTER_TWO_TRICKS = 6
REQUEST = old_surface.REQUEST
CROSS = old_surface.DECLINED_MARK
OPEN_TAG = old_surface.OPEN_TAG
NOTICE = old_surface.SEAT_NOTICE
NOTICE_MILLISECONDS = 4000
THREE_SECONDS_MILLISECONDS = 3000


def crosses(person: Page) -> Locator:
    """The marks on the page that a chair's person said no."""
    return person.get_by_title(SAID_NO, exact=True)


def unanswered(person: Page) -> Locator:
    """The marks on the page that a chair's person has not answered yet."""
    return person.get_by_title(NO_ANSWER_YET, exact=True)


def expect_no_answer_to_give(person: Page, answers: tuple[str, str] = (ACCEPT, PLAY_ON)) -> None:
    """The page offers none of the keys that answer a request."""
    for answer in answers:
        expect(button_of(person, answer)).to_have_count(0)


def opponents(table: PlayingTable) -> list[int]:
    return sorted(seat for seat in table.pages if seat != table.declarer_seat)


def expect_the_page_to_show_every_card_played(person: Page, played: int) -> None:
    """The page shows the table after `played` cards, its own hand and the other chairs' counts alike, so a tap on a
    key sends the table's latest version and is not refused as stale.
    """
    cards_left = 10 - played // 3
    expect(on_its_look(person, Family.HAND, {Look.TODAY: old_surface.own_cards})(person)).to_have_count(cards_left)
    expect(count_tags_of(person)).to_have_text([str(cards_left)] * 2)


def mark_on(person: Page, seat: int, selector: str) -> Locator:
    return on_its_look(person, Family.KONTRA, {Look.TODAY: old_surface.in_chair})(person, seat, selector)


def request(person: Page) -> Locator:
    """The request a chair asked, as a whole."""
    return on_its_look(person, Family.KONTRA, {Look.TODAY: old_surface.requests})(person)


def fan_spots(person: Page) -> Locator:
    """The card fans of the other chairs."""
    return on_its_look(person, Family.HAND, {Look.TODAY: old_surface.fan_spots})(person)


def result_stamp(person: Page) -> Locator:
    return on_its_look(person, Family.KONTRA, {Look.TODAY: old_surface.result_stamp})(person)


def result_stamp_author(person: Page) -> Locator:
    return on_its_look(person, Family.KONTRA, {Look.TODAY: old_surface.result_stamp_author})(person)


def expect_the_stamp(
    table: PlayingTable, word_key: Literal["result.shortened", "result.playedOpen"], by_seat: int
) -> None:
    for person in table.everyone:
        expect(result_stamp(person)).to_contain_text(text(SOURCE_LANGUAGE, word_key))
        expect(result_stamp_author(person)).to_have_text(table.names[by_seat][0])
        expect(request(person)).to_have_count(0)


def expect_nothing_to_overflow(person: Page, parts: str = old_surface.REQUEST_AND_NOTICE) -> None:
    """The page does not scroll sideways and every part the selector names lies inside the viewport."""
    assert_page_fits_its_width(person)
    viewport = person.viewport_size
    assert viewport is not None
    # One evaluation measures every part at once: a timed notice that leaves between two measurements is no failure.
    boxes = person.locator(parts).evaluate_all(
        "parts => parts.map(part => { const { x, width } = part.getBoundingClientRect(); return { x, width }; })"
    )
    for box in boxes:
        assert box["x"] >= 0
        assert box["x"] + box["width"] <= viewport["width"]


def expect_the_hand_and_the_strip_on_the_first_screen(person: Page) -> None:
    """The own hand and the strip of keys lie above the lower edge of the screen."""
    viewport = person.viewport_size
    assert viewport is not None
    for part in on_its_look(person, Family.HAND, {Look.TODAY: old_surface.own_hand_and_actions})(person).all():
        box = part.bounding_box()
        assert box is not None
        assert box["y"] + box["height"] <= viewport["height"]


def expect_a_refused_tap_to_show_the_failure_note(person: Page, command_path: str, tap: Callable[[], None]) -> None:
    """The table refuses the command that `tap` sends to `command_path`, and the page shows its failure note."""

    def refuse(route: Route) -> None:
        route.fulfill(status=409, content_type="application/json", body="{}")

    person.route(f"**{command_path}", refuse)
    tap()
    expect(on_its_look(person, Family.KONTRA, {Look.TODAY: old_surface.note})(person)).to_have_text(COMMAND_FAILED)
