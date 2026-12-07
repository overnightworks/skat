"""The new look's result card holds the game's course: the skat with its points and each trick with who played which
card, and the end line of a game that stopped early, or one line where the server could not give the sheet.

The sheet's own reading, from the list, is in `test_table_game_sheet` and `test_table_skatblock`.
"""

import re
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.playing import TABLE_GIVE_UP_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bock import BockTable
from tests.e2e.support.declaring import reload_and_wait
from tests.e2e.support.lampe import course_tricks, result_course, sheet_failure, weiter_key
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.ramsch import RamschTable
from tests.e2e.support.series import SHEET_ROUTE, server_error, sheet_skat_pairs

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

TRICKS = 10
CARDS = 30
CARDS_AFTER_ONE_TRICK = 3
CARDS_IN_THE_SKAT = 2
SKAT_EYES = re.compile(re.escape(text(SOURCE_LANGUAGE, "result.eyes", points="9")).replace("9", r"\d+"))
# A trick's row by its name, apart from the end line a course may close with, as a Ramsch of a random deal does when
# one seat took every trick.
TRICK_ROW = re.compile(
    "^" + re.escape(text(SOURCE_LANGUAGE, "table.sheetTrick", number="9")).replace("9", r"\d+") + "$"
)


def expect_the_course_to_hold_every_trick(person: Page, names: list[str]) -> None:
    """Ten tricks, each with its three cards named by who played them."""
    tricks = result_course(person).get_by_role("listitem", name=TRICK_ROW)
    expect(tricks).to_have_count(TRICKS)
    for number in range(TRICKS):
        for name in names:
            expect(tricks.nth(number).locator(".trick-card").get_by_role("img", name=name, exact=True)).to_have_count(1)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_every_seat_and_the_watcher_read_a_declared_games_course_in_the_result_and_reach_weiter(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_a_game(form_factor)
    table.play_out(CARDS)

    names = list(table.names.values())
    for person in table.everyone:
        expect_the_course_to_hold_every_trick(person, names)
        skat = sheet_skat_pairs(result_course(person)).first
        expect(skat.locator(".mini")).to_have_count(CARDS_IN_THE_SKAT)
        expect(skat).to_contain_text(text(SOURCE_LANGUAGE, "result.eyes", points=str(table.skat_points)))
    for person in table.pages.values():
        expect(weiter_key(person)).to_be_in_viewport()
    assert page_errors == []


def test_a_game_after_a_passed_in_hand_holds_its_course_in_the_result(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
) -> None:
    table = deal_a_game(PHONE, declaring=BockTable)
    table.play_out(CARDS)

    names = list(table.names.values())
    for person in table.everyone:
        expect_the_course_to_hold_every_trick(person, names)
        expect(sheet_failure(result_course(person))).to_have_count(0)
    assert page_errors == []


def test_the_course_comes_back_whole_after_a_reload_during_the_result(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(CARDS)
    names = list(table.names.values())
    expect_the_course_to_hold_every_trick(table.watcher, names)

    reload_and_wait(table.watcher)

    expect_the_course_to_hold_every_trick(table.watcher, names)
    assert page_errors == []


def test_a_game_given_up_in_its_first_trick_holds_that_trick_and_the_end_line_in_the_course(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(CARDS_AFTER_ONE_TRICK)
    table.declaring.step(table.declarer_seat, TABLE_GIVE_UP_SUFFIX)

    for person in table.everyone:
        tricks = course_tricks(person)
        expect(tricks).to_have_count(2)
        expect(tricks.last).to_contain_text(text(SOURCE_LANGUAGE, "result.givenUp"))
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_ramsch_result_holds_the_skat_and_every_trick_in_its_course(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = RamschTable(open_person, e2e_server, member_of, page_errors, form_factor)
    table.pass_all()
    table.play_out()

    names = list(table.names.values())
    for person in table.everyone:
        expect(sheet_skat_pairs(result_course(person)).first).to_contain_text(SKAT_EYES)
        expect_the_course_to_hold_every_trick(person, names)
    assert page_errors == []


def test_a_sheet_the_server_cannot_read_leaves_one_line_in_place_of_the_course_and_the_weiter_key(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    # The browser logs the failed read as a console error; that failure is the point of this test.
    table = RamschTable(open_person, e2e_server, member_of, page_errors, PHONE, console=False)
    person = table.pages[1]
    person.route(SHEET_ROUTE, server_error)
    table.pass_all()
    table.play_out()

    expect(sheet_failure(result_course(person))).to_have_text(text(SOURCE_LANGUAGE, "table.sheetFailed"))
    expect(course_tricks(person)).to_have_count(0)
    expect(weiter_key(person)).to_be_visible()
    assert page_errors == []
