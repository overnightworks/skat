from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.audio import open_at
from tests.e2e.support.browser import hide_the_tab
from tests.e2e.support.declaring import reload_and_wait
from tests.e2e.support.hands import PlayingTable, felt_cards, own_cards, room_in_motion, strip_point
from tests.e2e.support.looks import Look, look_of, show_on
from tests.e2e.support.motion import motion_played, watch_the_motion
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.style import STYLE_KEY
from tests.e2e.support.table_menu import menu_button, open_table_menu
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.declaring import DeclaringTable

pytestmark = pytest.mark.e2e

MOTION = "no-preference"
NEW_LOOK = text(SOURCE_LANGUAGE, "table.newLook")
# The seats play in this order, so the seat at a position has played once this many cards lie.
POSITIONS_IN_TURN = ("forehand", "middlehand", "rearhand")


def with_motion(own: Page) -> Page:
    """The seated player's page on a device that asks for no reduced motion, from the reload this makes on."""
    own.emulate_media(reduced_motion=MOTION)
    reload_and_wait(own)
    return own


def seats_thrown_onto_the_felt(page: Page) -> set[int]:
    """The seats whose card on the felt `page` has played a moment on since it was watched."""
    return {piece["seat"] for piece in motion_played(page) if piece["seat"] is not None}


def switch_the_look(person: Page, look: Look) -> None:
    """The person flips „Neuer Look (im Bau)“ in the menu of the surface she is on, which shows `look` from then on."""
    if look_of(person) is Look.TODAY:
        menu_button(person, STYLE_KEY).click()
    else:
        open_table_menu(person)
    person.get_by_role("switch", name=NEW_LOOK).click()
    show_on(person.context, look)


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


def test_a_card_played_from_open_cards_is_thrown_onto_the_felt_of_a_page_that_moves(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str]
) -> None:
    declaring = deal_a_declaring_table(PHONE)
    declaring.declare_through_the_api(action="declare", game="null", hand=True, ouvert=True, announcement="none")
    table = PlayingTable(declaring, None)
    onlooker = with_motion(declaring.others[0])
    watch_the_motion(onlooker)

    cards_until_the_declarers = POSITIONS_IN_TURN.index(declaring.declarer_position) + 1
    table.play_out(cards_until_the_declarers)

    expect(felt_cards(onlooker)).to_have_count(cards_until_the_declarers)
    assert table.declarer_seat in seats_thrown_onto_the_felt(onlooker)
    assert page_errors == []


def test_a_look_switched_on_within_a_trick_shows_the_trick_lying_and_throws_none_of_its_cards_again(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    own = with_motion(table.pages[table.declarer_seat])
    cards_lying = len(POSITIONS_IN_TURN) - 1
    table.play_out(cards_lying)
    expect(felt_cards(own)).to_have_count(cards_lying)
    if look_of(own) is not Look.TODAY:
        switch_the_look(own, Look.TODAY)
        expect(felt_cards(own)).to_have_count(cards_lying)
    watch_the_motion(own)

    switch_the_look(own, Look.LAMPE)

    expect(felt_cards(own)).to_have_count(cards_lying)
    assert seats_thrown_onto_the_felt(own) == set()
    assert page_errors == []


@pytest.mark.parametrize(
    ("device_motion", "overrides", "rooms_in_motion"),
    [
        ("no-preference", False, 1),
        ("reduce", False, 0),
        ("reduce", True, 1),
    ],
    ids=["the device allows motion", "the device asks for less", "the player overrides the device"],
)
def test_the_room_runs_a_motion_set_only_while_the_device_allows_it_or_the_player_overrides_it(
    deal_a_game: Callable[..., PlayingTable],
    open_person: Callable[..., Page],
    page_errors: list[str],
    device_motion: str,
    overrides: bool,
    rooms_in_motion: int,
) -> None:
    table = deal_a_game(PHONE)
    watcher = open_at(open_person, page_errors, table, reduced_motion=device_motion, **PHONE)
    if overrides:
        let_it_move(watcher)

    expect(room_in_motion(watcher)).to_have_count(rooms_in_motion)
    assert page_errors == []
