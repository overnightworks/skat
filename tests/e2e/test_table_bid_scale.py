from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.table.auction import AuctionAction
from skat.table.records import PlanMode
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.auction_told import auction_shown, shown, watch_the_auction, words_heard
from tests.e2e.support.audio import RECORDING_COUNT, tap, wait_for_recordings_decoded
from tests.e2e.support.bidding import (
    LIMIT_KEY,
    LIMIT_VALUE,
    PASS,
    STEP_KEY,
    UP_TO,
    YOU,
    BiddingTable,
    answer_of,
    chip,
    dealt_table,
    first_bid_above,
    limit_at,
    on_the_scale,
    own_plan,
    own_values,
    own_word,
    plan_ahead,
    step,
)
from tests.e2e.support.browser import abort_request
from tests.e2e.support.people import DESKTOP, FORM_FACTORS, WIDTHS
from tests.e2e.support.tables import RECONNECT_MILLISECONDS, chair_of
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

HOLD = text(SOURCE_LANGUAGE, "bid.hold")
PRESS_AND_HOLD = text(SOURCE_LANGUAGE, "bid.pressAndHold")
ALL_VALUES = text(SOURCE_LANGUAGE, "bid.allValues")
LOWEST_BID, SECOND_BID, THIRD_BID, *_, TOP_BID = VALID_BIDS
PASS_MARK = ".mark.pass"
STANDING_READ_ALOUD = ".counter .sr-only"
RECONNECTING = text(SOURCE_LANGUAGE, "table.reconnecting")
# The recordings a hearing seat has started with each thing it shows: a recording lasts longer than the table waits
# between two words, so the voice leaves every word unsaid but the last and holds no word back.
HEARD_WITH_EACH_SHOWN = [0, 0, 0, 0, 0, 1]
# Six words are told within two seconds; this leaves a loaded machine its time.
TOLD_WITHIN_MILLISECONDS = 15_000


def more_key(person: Page) -> Locator:
    """The key that opens the scale of all values and closes it again."""
    return person.get_by_role("button", name=ALL_VALUES, exact=True)


def scale(person: Page) -> Locator:
    return person.get_by_role("group", name=ALL_VALUES, exact=True)


def hold_key(person: Page) -> Locator:
    """The key that answers a bid with „Ja“."""
    return person.get_by_role("button", name=HOLD, exact=True)


def duel_as_read_by(table: BiddingTable, page: Page, bidder: str, listener: str) -> str:
    """The line `page` reads out for who bids against whom, by position; a seat reads its own name as „Du“."""
    seated = {"forehand": table.forehand, "middlehand": table.middlehand, "rearhand": table.rearhand}
    names = {
        chair["hand"]["position"]: YOU if seated[chair["hand"]["position"]] is page else chair["occupant_name"]
        for chair in answer_of(page, table)["chairs"]
    }
    return text(SOURCE_LANGUAGE, "table.duel", bidder=names[bidder], listener=names[listener])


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
    more = more_key(forehand)

    more.click()

    expect(more).to_have_attribute("aria-expanded", "true")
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
    expect(chip(forehand, limit)).to_have_attribute("aria-pressed", "true")
    assert own_plan(forehand, table) == limit_at(limit, PlanMode.ASK)
    assert own_word(forehand, table) == (AuctionAction.HOLD.value, SECOND_BID)

    step(table.middlehand, table, AuctionAction.BID, THIRD_BID)

    expect(on_the_scale(forehand, SECOND_BID)).to_be_disabled()

    more.click()

    expect(scale(forehand)).to_have_count(0)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_tap_picks_a_value_his_cards_reach_and_the_bidders_key_says_it_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    middlehand = table.middlehand
    jump = own_values(middlehand, table)[-1]
    more_key(middlehand).click()
    picked = on_the_scale(middlehand, jump)

    picked.click()

    expect(picked).to_have_attribute("aria-pressed", "true")
    expect(middlehand.locator(STEP_KEY)).to_have_text(str(jump))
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
    more_key(middlehand).click()
    high = on_the_scale(middlehand, above)

    high.click()

    expect(high).to_have_attribute("aria-pressed", "false")
    expect(middlehand.locator(LIMIT_KEY)).to_have_count(0)

    high.hover()
    middlehand.mouse.down()
    expect(high).to_have_attribute("aria-pressed", "true")
    middlehand.mouse.up()

    expect(middlehand.locator(STEP_KEY)).to_have_text(str(above))

    middlehand.locator(LIMIT_KEY).click()

    # Set on his turn, the limit bids for him at once: the next value, not the limit.
    expect(hold_key(table.forehand)).to_be_visible()
    expect(middlehand.locator(LIMIT_VALUE)).to_have_text(str(above))
    assert own_plan(middlehand, table) == limit_at(above, PlanMode.ASK)
    assert own_word(middlehand, table) == (AuctionAction.BID.value, LOWEST_BID)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_walks_the_scale_and_enter_picks_a_value_above_his_cards_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    middlehand = table.middlehand
    more_key(middlehand).press("Enter")
    values = scale(middlehand).get_by_role("button")
    expect(values).to_have_count(len(VALID_BIDS))

    values.first.focus()
    for index in range(len(VALID_BIDS)):
        expect(values.nth(index)).to_be_focused()
        if index < len(VALID_BIDS) - 1:
            middlehand.keyboard.press("Tab")
    middlehand.keyboard.press("Enter")

    expect(values.last).to_have_attribute("aria-pressed", "true")
    expect(middlehand.locator(STEP_KEY)).to_have_text(str(TOP_BID))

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
    chairs = answer_of(still, table)["chairs"]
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
        expect(chair_of(page, fore).locator(PASS_MARK)).to_have_count(1, timeout=TOLD_WITHIN_MILLISECONDS)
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


def test_a_seat_whose_stream_dropped_shows_the_auction_as_it_stands_and_follows_what_is_said_after(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    expected_request_failures: list[str],
) -> None:
    # The stream the test refuses is the console error the browser logs, so only script errors are recorded.
    expected_request_failures.append(f"{e2e_server.base_url}{TABLES_PATH}/")
    table = dealt_table(open_person, e2e_server, page_errors, DESKTOP, console=False)
    away = table.rearhand
    events = f"**{TABLES_PATH}/*{TABLE_EVENTS_SUFFIX}"

    away.route(events, abort_request)
    let_it_move(away)
    expect(away.get_by_role("status").filter(has_text=RECONNECTING)).to_be_visible()
    expect(away.get_by_text(duel_as_read_by(table, away, "middlehand", "forehand"), exact=True)).to_have_count(1)
    step(table.middlehand, table, AuctionAction.BID, LOWEST_BID)
    step(table.forehand, table, AuctionAction.PASS)

    away.unroute(events, abort_request)

    expect(away.locator(STANDING_READ_ALOUD)).to_have_text(str(LOWEST_BID), timeout=RECONNECT_MILLISECONDS)
    expect(away.get_by_text(duel_as_read_by(table, away, "rearhand", "middlehand"), exact=True)).to_have_count(1)

    step(table.rearhand, table, AuctionAction.BID, SECOND_BID)

    expect(away.locator(STANDING_READ_ALOUD)).to_have_text(str(SECOND_BID))
    assert page_errors == []
