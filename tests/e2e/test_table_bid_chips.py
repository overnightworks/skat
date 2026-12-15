from typing import TYPE_CHECKING

import pytest

from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import LANGUAGES
from tests.e2e.support.bidding import dealt_table, own_values
from tests.e2e.support.people import PHONE
from tests.e2e.support.server import AlwaysTheSameDeal
from tests.e2e.support.tables import expect_the_table_shown

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from skat.web.words import Language
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

# A deal whose middlehand reaches two three-digit suit values:
# its chips are wider than a phone's row unless the row wraps.
WIDE_CHIPS_DEAL_SEED = 2974
THREE_DIGITS = 100

pytestmark = [pytest.mark.e2e, pytest.mark.skat_server(random_source=AlwaysTheSameDeal(WIDE_CHIPS_DEAL_SEED))]


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_bid_chips_of_a_hand_with_two_three_digit_values_fit_a_phone_without_scrolling_sideways_in_each_language(
    open_person: Callable[..., Page],
    open_in_language: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    e2e_server: RunningServer,
    page_errors: list[str],
    language: Language,
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, PHONE)
    assert sum(value >= THREE_DIGITS for value in own_values(table.middlehand, table)) >= 2
    reader = open_in_language(member_of(table.middlehand), language, PHONE)
    reader.goto(f"{e2e_server.base_url}{TABLE_PAGE_PREFIX}{table.id}")
    expect_the_table_shown(reader)

    chips = reader.locator(".bid-chips")
    widths = chips.evaluate("row => [row.scrollWidth, row.clientWidth]")

    assert widths[0] <= widths[1]
