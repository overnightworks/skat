"""A person who may return to her own chair finds every other open chair locked, and sits in her own without a
question.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.people import FORM_FACTORS
from tests.e2e.support.tables import SIT_DOWN, chair_of, plate_of, sit_in

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

SIT_QUESTION = text(SOURCE_LANGUAGE, "table.sitQuestion")
LOCKED = text(SOURCE_LANGUAGE, "table.chairLocked")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_the_person_who_stood_up_finds_another_open_chair_locked_and_sits_in_her_own_without_the_question(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    seat = table.seat_at["rearhand"]
    other_seat = table.seat_at["middlehand"]
    returning = table.pages[seat]
    table.stand_up_through_the_api(other_seat)
    table.stand_up_through_the_api(seat)

    expect(chair_of(returning, other_seat).get_by_role("img", name=LOCKED)).to_be_visible()
    expect(chair_of(returning, other_seat).get_by_role("button", name=SIT_DOWN)).to_have_count(0)
    expect(chair_of(table.watcher, other_seat).get_by_role("button", name=SIT_DOWN)).to_be_visible()

    sit_in(returning, seat)

    expect(plate_of(returning, seat)).to_have_text(YOU)
    expect(returning.get_by_role("dialog", name=SIT_QUESTION)).to_have_count(0)
    expect(chair_of(returning, other_seat).get_by_role("img", name=LOCKED)).to_have_count(0)
