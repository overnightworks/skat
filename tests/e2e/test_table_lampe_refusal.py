"""What the new look „Unter der Lampe“ shows in the header summary while a refused give-up demands a level.

The module runs on `lampe` alone: today's surface draws no such header.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.web.playing import TABLE_GIVE_UP_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of
from tests.e2e.support.early_end import REFUSAL_DEAL, opponents, refuse_through_the_page
from tests.e2e.support.lampe import header_plaque
from tests.e2e.support.people import WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = [pytest.mark.e2e, REFUSAL_DEAL]

SCHNEIDER = text(SOURCE_LANGUAGE, "result.levelSchneider")
SCHWARZ = text(SOURCE_LANGUAGE, "result.levelSchwarz")
REFUSE_SCHNEIDER = text(SOURCE_LANGUAGE, "table.refuseDemands", level=SCHNEIDER)
REFUSE_SCHWARZ = text(SOURCE_LANGUAGE, "table.refuseDemands", level=SCHWARZ)
DEMANDED_SCHNEIDER = text(SOURCE_LANGUAGE, "result.demandedSchneider")
DEMANDED_SCHWARZ = text(SOURCE_LANGUAGE, "result.demandedSchwarz")


def expect_the_header_to_read(table: PlayingTable, demand: str) -> None:
    """Every viewer's header summary names the game and `demand` beside it."""
    for person in table.everyone:
        expect(header_plaque(person)).to_contain_text(demand)
        assert person.locator(".top").evaluate("row => row.scrollWidth <= row.clientWidth")


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_every_viewers_header_names_the_level_a_refusal_demands_and_the_stronger_one_after_a_second(
    deal_an_offer: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_offer(form_factor, declarer_ahead=True)
    for person in table.everyone:
        expect(header_plaque(person)).not_to_contain_text(DEMANDED_SCHNEIDER)

    refuse_through_the_page(table, REFUSE_SCHNEIDER)
    expect_the_header_to_read(table, DEMANDED_SCHNEIDER)

    table.declaring.step(opponents(table)[1], TABLE_GIVE_UP_SUFFIX)
    expect(button_of(table.pages[table.declarer_seat], REFUSE_SCHWARZ)).to_be_visible()
    refuse_through_the_page(table, REFUSE_SCHWARZ)
    expect_the_header_to_read(table, DEMANDED_SCHWARZ)
    for person in table.everyone:
        expect(header_plaque(person)).not_to_contain_text(DEMANDED_SCHNEIDER)
    assert page_errors == []
