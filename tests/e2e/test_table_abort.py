"""The seated players vote on the page to abort a hand while a chair of it is open: the menu's key takes two taps, the
others read the ask and answer it, and the hand ends at the majority with the felt empty.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.abort import TABLE_ABORT_AGREE_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of
from tests.e2e.support.early_end import REQUEST, THREE_SECONDS_MILLISECONDS
from tests.e2e.support.hands import PlayingTable, deal_playing_table
from tests.e2e.support.passed_in_series import refuse
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.result_card import waiting_for
from tests.e2e.support.table_menu import close_table_menu, menu_button
from tests.e2e.support.tables import chair_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

ABORT = text(SOURCE_LANGUAGE, "table.abort")
ABORT_SURE = text(SOURCE_LANGUAGE, "table.abortSure")
WAIT = text(SOURCE_LANGUAGE, "table.abortWait")
ABORTED = text(SOURCE_LANGUAGE, "table.aborted")
COMMAND_FAILED = text(SOURCE_LANGUAGE, "table.commandFailed")
NO_ANSWER_YET = text(SOURCE_LANGUAGE, "table.noAnswerYet")
STAND_UP = text(SOURCE_LANGUAGE, "table.standUp")
RUN_OUT_TIMEOUT_MILLISECONDS = 3 * THREE_SECONDS_MILLISECONDS


def wants_to_abort(name: str) -> str:
    return text(SOURCE_LANGUAGE, "table.wantsToAbort", name=name)


def propose(proposer: Page) -> None:
    """The first tap on the menu's key arms it, the second sends the proposal."""
    menu_button(proposer, ABORT).click()
    menu_button(proposer, ABORT_SURE).click()


def expect_no_answer_to_give(person: Page) -> None:
    for answer in (ABORT, WAIT):
        expect(button_of(person, answer)).to_have_count(0)


@pytest.fixture
def deal_a_waiting_hand(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> Callable[..., tuple[PlayingTable, Page, Page]]:
    """A game in play whose rearhand has stood up: the table with its two seated pages, who proposes and who answers."""

    def deal(form_factor: dict[str, Any], *, console: bool = True) -> tuple[PlayingTable, Page, Page]:
        table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor, console=console)
        leaver_seat = table.seat_at["rearhand"]
        table.stand_up_through_the_api(leaver_seat)
        proposer_seat, answerer_seat = (seat for seat in table.pages if seat != leaver_seat)
        proposer, answerer = table.pages[proposer_seat], table.pages[answerer_seat]
        for person in (proposer, answerer):
            expect(menu_button(person, ABORT)).to_be_visible()
            close_table_menu(person)
        return table, proposer, answerer

    return deal


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_person_taps_the_key_twice_the_other_agrees_and_the_hand_ends_aborted(
    deal_a_waiting_hand: Callable[..., tuple[PlayingTable, Page, Page]],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table, proposer, answerer = deal_a_waiting_hand(form_factor)
    proposer_name = table.names[table.seat_of(proposer)]
    answerer_seat = table.seat_of(answerer)
    answerer_name = table.names[answerer_seat]
    expect(menu_button(table.watcher, ABORT)).to_have_count(0)
    close_table_menu(table.watcher)

    menu_button(proposer, ABORT).click()

    expect(menu_button(proposer, ABORT_SURE)).to_be_visible()
    expect(answerer.locator(REQUEST)).to_have_count(0)

    menu_button(proposer, ABORT_SURE).click()

    expect(answerer.get_by_text(wants_to_abort(proposer_name))).to_be_visible()
    expect(button_of(answerer, ABORT)).to_be_visible()
    expect(button_of(answerer, WAIT)).to_be_visible()
    expect(proposer.get_by_text(waiting_for([answerer_name]))).to_be_visible()
    expect_no_answer_to_give(proposer)
    expect(menu_button(proposer, ABORT)).to_have_count(0)
    close_table_menu(proposer)
    expect(chair_of(proposer, answerer_seat).get_by_title(NO_ANSWER_YET, exact=True)).to_be_visible()
    expect(table.watcher.get_by_text(wants_to_abort(proposer_name))).to_be_visible()
    expect_no_answer_to_give(table.watcher)

    button_of(answerer, ABORT).click()

    for person in (proposer, answerer, table.watcher):
        expect(person.get_by_text(ABORTED)).to_be_visible()
        expect(person.locator(REQUEST)).to_have_count(0)
        expect(person.locator(".fan-spot")).to_have_count(0)
        expect(menu_button(person, ABORT)).to_have_count(0)
    for person in (proposer, answerer):
        expect(menu_button(person, STAND_UP)).to_be_visible()
    view = table.view(answerer_seat)
    assert view["hand"] is None
    assert view["aborted"] == {"next_dealer_seat": None}
    assert view["result"] is None
    assert page_errors == []


def test_a_no_takes_the_proposal_away_and_the_key_is_offered_again(
    deal_a_waiting_hand: Callable[..., tuple[PlayingTable, Page, Page]], page_errors: list[str]
) -> None:
    table, proposer, answerer = deal_a_waiting_hand(PHONE)
    propose(proposer)
    expect(answerer.locator(REQUEST)).to_be_visible()

    button_of(answerer, WAIT).click()

    for person in (proposer, answerer):
        expect(person.locator(REQUEST)).to_have_count(0)
        expect(menu_button(person, ABORT)).to_be_visible()
    assert table.view(table.seat_of(answerer))["hand"]["abort"] is None
    assert page_errors == []


def test_the_armed_key_runs_out_after_three_seconds_and_sends_nothing(
    deal_a_waiting_hand: Callable[..., tuple[PlayingTable, Page, Page]], page_errors: list[str]
) -> None:
    table, proposer, answerer = deal_a_waiting_hand(PHONE)

    menu_button(proposer, ABORT).click()

    expect(menu_button(proposer, ABORT_SURE)).to_be_visible()
    expect(menu_button(proposer, ABORT)).to_be_visible(timeout=RUN_OUT_TIMEOUT_MILLISECONDS)
    expect(answerer.locator(REQUEST)).to_have_count(0)
    assert table.view(table.seat_of(answerer))["hand"]["abort"] is None
    assert page_errors == []


def test_a_refused_yes_shows_the_failure_and_offers_the_key_again(
    deal_a_waiting_hand: Callable[..., tuple[PlayingTable, Page, Page]],
) -> None:
    # The browser logs the refused yes as a console error; that refusal is the point of this test.
    table, proposer, answerer = deal_a_waiting_hand(PHONE, console=False)

    proposer.route(f"**{table.declaring.api_path}{TABLE_ABORT_AGREE_SUFFIX}", refuse)
    propose(proposer)

    expect(proposer.get_by_role("status").filter(has_text=COMMAND_FAILED)).to_be_visible()
    expect(menu_button(proposer, ABORT)).to_be_enabled()
    expect(answerer.locator(REQUEST)).to_have_count(0)
