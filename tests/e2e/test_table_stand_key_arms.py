"""While a hand runs, the menu's stand-up row keeps its word, and the first tap only arms it."""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.people import FORM_FACTORS
from tests.e2e.support.table_menu import menu_button

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

STAND_UP = text(SOURCE_LANGUAGE, "table.standUp")
STAND_UP_ARMED = text(SOURCE_LANGUAGE, "table.standUpArmed")


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_the_menu_row_keeps_its_word_and_the_first_tap_only_arms_it(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    seat = table.seat_at["rearhand"]
    person = table.pages[seat]
    key = menu_button(person, STAND_UP)

    expect(key).to_be_visible()

    key.click()

    expect(person.get_by_role("button", name=STAND_UP_ARMED)).to_be_visible()
    assert table.view(seat)["hand"]["waiting_seat"] is None
