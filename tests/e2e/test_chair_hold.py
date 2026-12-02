from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.tables import (
    SIT_DOWN,
    assert_never_reloaded,
    chair_of,
    mark_page,
    open_new_table,
    plate_of,
    sit_in,
    watch,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

SEAT_AWAY = text(SOURCE_LANGUAGE, "table.seatAway")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")
CHAIR_HOLD_SECONDS = 5
FREED_WITHIN_MILLISECONDS = (CHAIR_HOLD_SECONDS + 10) * 1000


# A chair hold short enough for a browser to wait out.
pytestmark = [pytest.mark.e2e, pytest.mark.skat_server(chair_hold_seconds=CHAIR_HOLD_SECONDS)]


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_away_members_chair_turns_free_on_every_open_page_after_the_hold_and_the_next_member_takes_it(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    opener = record_page_errors(open_person(username="anna", **form_factor), page_errors)
    path = open_new_table(opener, e2e_server)
    onlooker = record_page_errors(open_person(username="ben", **form_factor), page_errors)
    watch(onlooker, e2e_server, path)
    mark_page(onlooker)
    opener.close()
    expect(plate_of(onlooker, 1)).to_contain_text(SEAT_AWAY)

    expect(chair_of(onlooker, 1).get_by_role("button", name=SIT_DOWN)).to_be_visible(timeout=FREED_WITHIN_MILLISECONDS)
    expect(plate_of(onlooker, 1)).not_to_contain_text("anna")
    sit_in(onlooker, 1)

    expect(plate_of(onlooker, 1)).to_have_text(YOU)
    assert_never_reloaded(onlooker)
