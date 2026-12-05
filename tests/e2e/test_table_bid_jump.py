from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.engine.bidding import VALID_BIDS
from skat.table.auction import AuctionAction
from tests.e2e.support.bidding import (
    dealt_table,
    first_bid_above,
    jump_readers,
    jump_to,
    own_plan,
    own_steps,
    own_values,
    plan_ahead,
    step,
)
from tests.e2e.support.people import WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

LOWEST_BID = VALID_BIDS[0]


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_value_picked_before_the_turn_is_said_at_once_as_the_next_bid_with_no_value_between(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    rearhand = table.rearhand
    jump = own_values(rearhand, table)[-1]
    readers = jump_readers(rearhand)

    readers.pick_a_value(rearhand, jump)

    expect(readers.jump_key(rearhand).locator(".says")).to_have_text(str(jump))
    readers.expect_the_jump_word(rearhand, jumps=True)

    readers.jump_key(rearhand).click()

    readers.expect_a_jump_shown(rearhand, jump)
    assert own_plan(rearhand, table) == {**jump_to(jump), "mode": None}

    step(table.middlehand, table, AuctionAction.BID, LOWEST_BID)
    step(table.forehand, table, AuctionAction.HOLD)
    step(table.middlehand, table, AuctionAction.PASS)

    assert own_steps(rearhand, table) == [(AuctionAction.BID.value, jump)]
    assert own_plan(rearhand, table) is None
    readers.expect_no_limit_shown(rearhand)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_jump_the_standing_bid_has_reached_stays_dimmed_until_its_owner_takes_it_back(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    rearhand = table.rearhand
    jump = own_values(rearhand, table)[-1]
    readers = jump_readers(rearhand)
    plan_ahead(rearhand, table, jump_to(jump))

    readers.expect_a_jump_shown(rearhand, jump)

    step(table.middlehand, table, AuctionAction.BID, jump)
    step(table.forehand, table, AuctionAction.PASS)

    readers.expect_a_jump_shown(rearhand, jump, dropped=True)
    expect(readers.step_key_says(rearhand)).to_have_text(str(first_bid_above(jump)))
    assert own_steps(rearhand, table) == []

    readers.take_the_jump_back(rearhand)

    readers.expect_no_limit_shown(rearhand)
    assert own_plan(rearhand, table) is None
