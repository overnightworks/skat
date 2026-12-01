import json
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.support.audio import open_at
from tests.e2e.support.browser import hide_the_tab
from tests.e2e.support.declaring import reload_and_wait
from tests.e2e.support.hands import felt_cards, own_cards, room_in_motion, strip_point
from tests.e2e.support.people import PHONE, WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

MOTION = "no-preference"
SETTINGS_KEY = "skat.settings"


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

    first = own_cards(own).locator("button").first
    first.tap(position=strip_point(first))
    lifted = own.get_by_role("button", pressed=True)
    lifted.tap(position=strip_point(lifted))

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


@pytest.mark.parametrize(
    ("device_motion", "stored", "rooms_in_motion"),
    [
        ("no-preference", {}, 1),
        ("reduce", {}, 0),
        ("reduce", {"replayMotion": True}, 1),
    ],
    ids=["the device allows motion", "the device asks for less", "the player overrides the device"],
)
def test_the_room_runs_a_motion_set_only_while_the_device_allows_it_or_the_player_overrides_it(
    deal_a_game: Callable[..., PlayingTable],
    open_person: Callable[..., Page],
    page_errors: list[str],
    device_motion: str,
    stored: dict[str, object],
    rooms_in_motion: int,
) -> None:
    table = deal_a_game(PHONE)
    watcher = open_at(open_person, page_errors, table, reduced_motion=device_motion, **PHONE)
    watcher.evaluate("([key, record]) => localStorage.setItem(key, record)", [SETTINGS_KEY, json.dumps(stored)])
    reload_and_wait(watcher)

    expect(room_in_motion(watcher)).to_have_count(rooms_in_motion)
    assert page_errors == []
