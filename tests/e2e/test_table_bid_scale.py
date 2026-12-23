from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.table.auction import AuctionAction
from skat.table.records import PlanMode
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.auction_told import auction_shown, shown, watch_the_auction, words_heard
from tests.e2e.support.audio import RECORDING_COUNT, tap, wait_for_recordings_decoded
from tests.e2e.support.bidding import (
    LIMIT_KEY,
    PASS,
    STEP_KEY,
    UP_TO,
    BiddingTable,
    bid_bar_of,
    bid_readers,
    dealt_table,
    duel_as_read_by,
    first_bid_above,
    limit_at,
    on_the_scale,
    own_plan,
    own_values,
    own_word,
    pass_marks_of,
    plan_ahead,
    step,
)
from tests.e2e.support.deal import skat_cards_of
from tests.e2e.support.looks import Look, look_of
from tests.e2e.support.people import FORM_FACTORS, WIDTHS
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.deal_pause import HeldDealPause
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

HOLD = text(SOURCE_LANGUAGE, "bid.hold")
PRESS_AND_HOLD = text(SOURCE_LANGUAGE, "bid.pressAndHold")
ALL_VALUES = text(SOURCE_LANGUAGE, "bid.allValues")
LOWEST_BID, SECOND_BID, THIRD_BID, *_, TOP_BID = VALID_BIDS
# The recordings a hearing seat has started with each thing it shows: a recording lasts longer than the table waits
# between two words, so the voice leaves every word unsaid but the last and holds no word back.
HEARD_WITH_EACH_SHOWN = [0, 0, 0, 0, 0, 1]
# Six words are told within two seconds; this leaves a loaded machine its time.
TOLD_WITHIN_MILLISECONDS = 15_000


def scale(person: Page) -> Locator:
    return person.get_by_role("group", name=ALL_VALUES, exact=True)


def hold_key(person: Page) -> Locator:
    """The key that answers a bid with „Ja“."""
    return person.get_by_role("button", name=HOLD, exact=True)


def expect_everyone_to_read_the_duel(table: BiddingTable, bidder: str, listener: str) -> None:
    for page in table.everyone:
        expect(page.get_by_text(duel_as_read_by(table, page, bidder, listener), exact=True)).to_have_count(1)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_scale_marks_what_is_bid_and_what_his_cards_reach_and_a_value_picked_while_answering_becomes_his_limit(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    forehand = table.forehand
    limit = own_values(forehand, table)[-1]
    step(table.middlehand, table, AuctionAction.BID, SECOND_BID)
    expect(hold_key(forehand)).to_be_visible()
    bar = bid_readers(forehand)

    bar.open_the_scale(forehand)

    expect(on_the_scale(forehand, LOWEST_BID)).to_be_disabled()
    expect(on_the_scale(forehand, SECOND_BID)).to_be_enabled()
    expect(on_the_scale(forehand, first_bid_above(limit))).to_contain_text(PRESS_AND_HOLD)
    expect(scale(forehand).get_by_text(PRESS_AND_HOLD)).to_have_count(1)

    on_the_scale(forehand, limit).click()

    expect(hold_key(forehand)).to_be_visible()
    expect(forehand.locator(LIMIT_KEY)).to_have_text(f"{UP_TO} {limit}")

    forehand.locator(LIMIT_KEY).click()

    # Set on his turn, the limit answers for him at once.
    expect(hold_key(forehand)).to_have_count(0)
    bar.expect_the_limit_at(forehand, limit)
    assert own_plan(forehand, table) == limit_at(limit, PlanMode.ASK)
    assert own_word(forehand, table) == (AuctionAction.HOLD.value, SECOND_BID)

    step(table.middlehand, table, AuctionAction.BID, THIRD_BID)

    expect(on_the_scale(forehand, SECOND_BID)).to_be_disabled()

    bar.close_the_scale(forehand)


def expect_the_scale_to_stand_at(person: Page, value: int, out_of_sight: int) -> None:
    bid_readers(person).open_the_scale(person)
    expect(on_the_scale(person, value)).to_be_in_viewport(ratio=1)
    expect(on_the_scale(person, out_of_sight)).not_to_be_in_viewport()
    if look_of(person) is Look.LAMPE:
        # The values come a frame late, so the scale holds their height before: nothing may move when they do.
        height, reserved = scale(person).evaluate(
            "(box) => [box.getBoundingClientRect().height, parseFloat(getComputedStyle(box).minHeight)]"
        )
        assert height == pytest.approx(reserved)


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_the_scale_stands_at_the_standing_value_after_a_bid_and_after_a_reload(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    forehand = table.forehand
    high = VALID_BIDS[len(VALID_BIDS) // 2]

    step(table.middlehand, table, AuctionAction.BID, high)

    expect(hold_key(forehand)).to_be_visible()
    expect_the_scale_to_stand_at(forehand, high, out_of_sight=LOWEST_BID)

    forehand.reload()

    expect_the_scale_to_stand_at(forehand, high, out_of_sight=LOWEST_BID)


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_the_scale_of_a_new_hand_stands_at_its_first_value_wherever_the_last_one_was_left(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    held_deal_pause: HeldDealPause,
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    forehand = table.forehand
    bid_readers(forehand).open_the_scale(forehand)
    on_the_scale(forehand, TOP_BID).scroll_into_view_if_needed()
    expect(on_the_scale(forehand, LOWEST_BID)).not_to_be_in_viewport()

    for passing in (table.middlehand, table.rearhand, forehand):
        step(passing, table, AuctionAction.PASS)
    expect(scale(forehand)).to_have_count(0)
    held_deal_pause.release()

    expect(skat_cards_of(forehand)).to_have_count(2)
    expect(bid_bar_of(forehand)).to_have_count(1)
    expect_the_scale_to_stand_at(forehand, LOWEST_BID, out_of_sight=TOP_BID)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_tap_picks_a_value_his_cards_reach_and_the_bidders_key_says_it_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    middlehand = table.middlehand
    jump = own_values(middlehand, table)[-1]
    bid_readers(middlehand).open_the_scale(middlehand)
    picked = on_the_scale(middlehand, jump)

    picked.click()

    expect(picked).to_have_attribute("aria-pressed", "true")
    expect(bid_readers(middlehand).step_key_says(middlehand)).to_have_text(str(jump))
    expect(middlehand.locator(LIMIT_KEY)).to_have_text(f"{UP_TO} {jump}")

    middlehand.locator(STEP_KEY).click()

    expect(hold_key(table.forehand)).to_be_visible()
    assert own_word(middlehand, table) == (AuctionAction.BID.value, jump)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_tap_above_his_cards_picks_nothing_and_a_hold_picks_the_value_for_a_limit_no_game_of_his_reaches(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    middlehand = table.middlehand
    above = first_bid_above(own_values(middlehand, table)[-1])
    bar = bid_readers(middlehand)
    bar.open_the_scale(middlehand)
    high = on_the_scale(middlehand, above)

    high.click()

    expect(high).to_have_attribute("aria-pressed", "false")
    bar.expect_no_limit_key(middlehand)

    high.hover()
    middlehand.mouse.down()
    expect(high).to_have_attribute("aria-pressed", "true")
    middlehand.mouse.up()

    expect(bar.step_key_says(middlehand)).to_have_text(str(above))

    middlehand.locator(LIMIT_KEY).click()

    # Set on his turn, the limit bids for him at once: the next value, not the limit.
    expect(hold_key(table.forehand)).to_be_visible()
    bar.expect_the_limit_value(middlehand, above)
    assert own_plan(middlehand, table) == limit_at(above, PlanMode.ASK)
    assert own_word(middlehand, table) == (AuctionAction.BID.value, LOWEST_BID)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_walks_the_scale_and_enter_picks_a_value_above_his_cards_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    middlehand = table.middlehand
    bid_readers(middlehand).open_the_scale(middlehand, by_keyboard=True)
    values = scale(middlehand).get_by_role("button")
    expect(values).to_have_count(len(VALID_BIDS))

    values.first.focus()
    for index in range(len(VALID_BIDS)):
        expect(values.nth(index)).to_be_focused()
        if index < len(VALID_BIDS) - 1:
            middlehand.keyboard.press("Tab")
    middlehand.keyboard.press("Enter")

    expect(values.last).to_have_attribute("aria-pressed", "true")
    expect(bid_readers(middlehand).step_key_says(middlehand)).to_have_text(str(TOP_BID))

    middlehand.locator(STEP_KEY).press("Enter")

    expect(hold_key(table.forehand)).to_be_visible()
    assert own_word(middlehand, table) == (AuctionAction.BID.value, TOP_BID)


@pytest.mark.parametrize("motion_set", ["dezent", "verspielt"])
@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_two_plans_words_show_one_by_one_alike_on_two_seats_the_voice_never_slowing_them_and_at_once_without_motion(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    motion_set: str,
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    moving, still = (table.forehand, table.rearhand), table.watcher
    hearing = table.rearhand
    chairs = table.answer_to(still)["chairs"]
    fore, middle, rear = (
        next(chair["seat"] for chair in chairs if chair["hand"]["position"] == position)
        for position in ("forehand", "middlehand", "rearhand")
    )
    for page in moving:
        let_it_move(page, motion_set)
    tap(hearing)
    wait_for_recordings_decoded(hearing, RECORDING_COUNT)
    expect_everyone_to_read_the_duel(table, "middlehand", "forehand")
    for page in table.everyone:
        watch_the_auction(page)
    plan_ahead(table.forehand, table, limit_at(SECOND_BID, PlanMode.FIXED))

    plan_ahead(table.middlehand, table, limit_at(THIRD_BID, PlanMode.ASK))

    for page in table.everyone:
        expect(pass_marks_of(page, fore)).to_have_count(1, timeout=TOLD_WITHIN_MILLISECONDS)
    silent: dict[int, tuple[str | None, bool]] = {fore: (None, False), middle: (None, False), rear: (None, False)}
    word_by_word = [
        shown("", silent),
        shown(str(LOWEST_BID), {**silent, middle: (str(LOWEST_BID), False)}),
        shown(str(LOWEST_BID), {**silent, middle: (str(LOWEST_BID), False), fore: (HOLD, False)}),
        shown(str(SECOND_BID), {**silent, middle: (str(SECOND_BID), False), fore: (HOLD, False)}),
        shown(str(THIRD_BID), {**silent, middle: (str(THIRD_BID), False), fore: (HOLD, False)}),
        shown(str(THIRD_BID), {**silent, middle: (str(THIRD_BID), False), fore: (PASS, True)}),
    ]
    for page in moving:
        assert auction_shown(page) == word_by_word
    assert words_heard(hearing) == HEARD_WITH_EACH_SHOWN
    assert auction_shown(still) == [word_by_word[0], word_by_word[-1]]
    expect_everyone_to_read_the_duel(table, "rearhand", "middlehand")
    assert page_errors == []
