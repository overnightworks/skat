"""A seated person stands up during a hand from the page with an armed key; the others read it once, and the person
who stood up watches with the plus on the old chair.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.hands import deal_playing_table, own_hand, plaque_of
from tests.e2e.support.page_states import said
from tests.e2e.support.people import FORM_FACTORS, PHONE
from tests.e2e.support.table_menu import menu_button
from tests.e2e.support.tables import SIT_DOWN, chair_of, plate_of, turn_chair_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

STAND_UP = text(SOURCE_LANGUAGE, "table.standUp")
STAND_UP_ARMED = text(SOURCE_LANGUAGE, "table.standUpArmed")
SEAT_FREE = text(SOURCE_LANGUAGE, "table.seatFree")
WAITING_FOR_PLAYERS = text(SOURCE_LANGUAGE, "table.waitingForPlayers")


def stands_up_through_the_key(person: Page) -> None:
    menu_button(person, STAND_UP).click()
    person.get_by_role("button", name=STAND_UP_ARMED).click()


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_the_second_tap_stands_up_and_the_others_read_it_once_while_the_person_watches_with_a_plus_on_the_old_chair(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    seat = table.seat_at["rearhand"]
    name = table.names[seat]
    person = table.pages[seat]
    others = [other for other_seat, other in table.pages.items() if other_seat != seat]
    notice = text(SOURCE_LANGUAGE, "table.standUpNotice", name=name)

    stands_up_through_the_key(person)

    for other in (*others, table.watcher):
        expect(said(other, notice)).to_have_count(1)
        expect(plate_of(other, seat)).to_have_text(SEAT_FREE)
        expect(turn_chair_of(other)).to_have_count(0)
    expect(plate_of(person, seat)).to_have_text(SEAT_FREE)
    expect(own_hand(person)).to_have_count(0)
    expect(said(person, notice)).to_have_count(0)
    expect(chair_of(person, seat).get_by_role("button", name=SIT_DOWN)).to_be_visible()
    expect(menu_button(person, STAND_UP)).to_have_count(0)


def test_the_plaque_says_that_the_hand_waits_while_a_chair_is_open(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE)

    table.stand_up_through_the_api(table.seat_at["rearhand"])

    for person in (table.pages[table.seat_at["forehand"]], table.watcher):
        expect(plaque_of(person)).to_contain_text(WAITING_FOR_PLAYERS)
    assert page_errors == []
