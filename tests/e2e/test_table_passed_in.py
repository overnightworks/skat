from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import gives, next_dealer, pass_marks_of, passed_in_table
from tests.e2e.support.people import WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.deal_pause import HeldDealPause
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

PASSED_IN = text(SOURCE_LANGUAGE, "table.passedIn")
SEATED = 3


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_after_three_passes_every_viewer_sees_eingepasst_with_every_chair_out_and_who_gives_next(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    held_deal_pause: HeldDealPause,
) -> None:
    table = passed_in_table(open_person, e2e_server, page_errors, form_factor)
    _, dealer = next_dealer(table)

    for person in table.everyone:
        expect(person.get_by_text(PASSED_IN, exact=True)).to_be_visible()
        expect(person.get_by_text(gives(dealer), exact=True)).to_be_visible()
        expect(pass_marks_of(person)).to_have_count(SEATED)
