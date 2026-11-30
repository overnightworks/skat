from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.audio import open_at
from tests.e2e.support.browser import hide_the_tab
from tests.e2e.support.declaring import reload_and_wait
from tests.e2e.support.hands import INSIDE_THE_VISIBLE_STRIP
from tests.e2e.support.people import PHONE, WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

TRICK = text(SOURCE_LANGUAGE, "play.trick")
MOTION = "no-preference"


def felt_cards(page: Page) -> Locator:
    return page.get_by_role("list", name=TRICK, exact=True).get_by_role("listitem")


def with_motion(own: Page) -> Page:
    """The seated player's page on a device that asks for no reduced motion, from the reload this makes on."""
    own.emulate_media(reduced_motion=MOTION)
    reload_and_wait(own)
    return own


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_card_played_while_the_page_watches_lands_on_the_felt(
    deal_a_game: Callable[..., PlayingTable],
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_a_game(form_factor)
    moving = open_at(open_person, page_errors, table, reduced_motion=MOTION, **form_factor)
    leader = table.turn_seat()

    table.play_out(1)

    # The table's own watcher asks for reduced motion and the other one moves: the card lies on the felt of both.
    for watcher in (moving, table.watcher):
        expect(felt_cards(watcher)).to_have_count(1)
        expect(felt_cards(watcher)).to_contain_text(table.names[leader])
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_page_opened_or_reloaded_within_a_trick_shows_the_cards_played_and_the_next_card(
    deal_a_game: Callable[..., PlayingTable],
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_a_game(form_factor)
    table.play_out(1)
    joined = open_at(open_person, page_errors, table, reduced_motion=MOTION, **form_factor)
    expect(felt_cards(joined)).to_have_count(1)

    reload_and_wait(joined)
    expect(felt_cards(joined)).to_have_count(1)

    table.play_out(1)

    expect(felt_cards(joined)).to_have_count(2)
    assert page_errors == []


def test_a_card_played_while_the_window_is_hidden_lies_on_the_felt(
    deal_a_game: Callable[..., PlayingTable],
    open_person: Callable[..., Page],
    page_errors: list[str],
) -> None:
    table = deal_a_game(PHONE)
    watcher = open_at(open_person, page_errors, table, reduced_motion=MOTION, **PHONE)
    hide_the_tab(watcher, hidden=True)

    table.play_out(1)

    expect(felt_cards(watcher)).to_have_count(1)
    assert page_errors == []


def test_the_viewers_own_card_tapped_twice_lies_on_the_felt_of_a_page_that_moves(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    own = with_motion(table.pages[table.turn_seat()])

    old_surface.own_cards(own).locator("button").first.tap(position=INSIDE_THE_VISIBLE_STRIP)
    own.get_by_role("button", pressed=True).tap(position=INSIDE_THE_VISIBLE_STRIP)

    expect(felt_cards(own)).to_have_count(1)
    assert page_errors == []


def test_a_card_the_viewers_seat_played_on_another_device_lies_on_the_felt_of_a_page_that_moves(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    own = with_motion(table.pages[table.turn_seat()])

    table.play_out(1)

    expect(felt_cards(own)).to_have_count(1)
    assert page_errors == []
