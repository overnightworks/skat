"""The deal as a seated player's page of the new look sees it: the page holds every card at once, and its bid control
waits until the cards have landed, a tap or a key press."""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.tables import TABLES_PATH
from tests.e2e.support.bidding import bid_bar_of
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.deal import count_tags_of, skat_cards_of
from tests.e2e.support.hands import own_cards
from tests.e2e.support.motion import hold_the_clock, run_until
from tests.e2e.support.people import PHONE
from tests.e2e.support.tables import open_new_table, sit_through_the_api, table_id_of, watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

# Whether the bid control waits is no matter of the width, so its proof runs at one.
ONE_WIDTH = [pytest.param(PHONE, id="390")]
MOVES = "no-preference"
ASKS_FOR_LESS = "reduce"


def expect_every_card(page: Page, answer: dict[str, Any]) -> None:
    """The page shows the own hand, the other chairs' counts and the skat as the server's answer holds them."""
    others = [str(chair["hand"]["card_count"]) for chair in answer["chairs"] if not chair["is_mine"]]
    expect(own_cards(page)).to_have_count(len(answer["hand"]["own_cards"]))
    expect(count_tags_of(page)).to_have_text(others)
    expect(skat_cards_of(page)).to_have_count(answer["hand"]["skat_count"])


def page_that_sees_the_deal(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    *,
    reduced_motion: str = MOVES,
) -> Page:
    """A seated player's page that looked on while its table's hand was dealt and holds every card of it, with a clock
    only the test moves."""

    def person(username: str, **options: Any) -> Page:
        return record_page_errors(open_person(username=username, **options, **form_factor), page_errors)

    path = open_new_table(person("anna"), server)
    seen = person("ben", reduced_motion=reduced_motion)
    hold_the_clock(seen)
    watch(seen, server, path)
    sit_through_the_api(seen, server, path, 2)
    # The sit that fills the third chair deals.
    sit_through_the_api(person("cleo"), server, path, 3)
    expect_every_card(seen, seen.request.get(f"{server.base_url}{TABLES_PATH}/{table_id_of(path)}").json())
    return seen


def tap_the_page(page: Page) -> None:
    size = page.viewport_size
    assert size is not None
    page.mouse.click(size["width"] / 2, size["height"] / 2)


def press_a_key(page: Page) -> None:
    page.keyboard.press("Tab")


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_page_that_moves_gets_the_bid_control_only_once_the_clock_has_passed_the_deal(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)

    expect(bid_bar_of(seen)).to_have_count(0)
    assert run_until(seen, bid_bar_of(seen), 1) > 0


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
@pytest.mark.parametrize(
    "end_the_deal",
    [pytest.param(tap_the_page, id="a tap on the page"), pytest.param(press_a_key, id="a key press")],
)
def test_the_bid_control_stands_while_the_clock_still_stands_inside_the_deal_right_after(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    end_the_deal: Callable[[Page], None],
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)
    expect(bid_bar_of(seen)).to_have_count(0)

    end_the_deal(seen)

    expect(bid_bar_of(seen)).to_have_count(1)


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_modifier_key_pressed_alone_leaves_the_bid_control_waiting_for_the_deal(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)

    seen.keyboard.press("Shift")

    assert run_until(seen, bid_bar_of(seen), 1) > 0


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_page_that_asks_for_less_motion_gets_the_bid_control_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor, reduced_motion=ASKS_FOR_LESS)

    expect(bid_bar_of(seen)).to_have_count(1)


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_reload_inside_the_deal_brings_the_bid_control_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)
    expect(bid_bar_of(seen)).to_have_count(0)

    seen.reload()

    expect(bid_bar_of(seen)).to_have_count(1)
