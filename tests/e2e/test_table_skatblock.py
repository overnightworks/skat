"""The new look's list of the series, the Skatblock: the keys that close it and return from a game's sheet, its
sentences for an empty or an unread list, the order of its games, the Bock mark of a game and the putters beside
the skat.

What both looks share of the list and the sheet is in `test_table_game_sheet` and `test_table_series`.
"""

from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bock import BockRamschTable
from tests.e2e.support.lampe import block_close_key, bock_marks, sheet_back_key
from tests.e2e.support.passed_in_series import game_count
from tests.e2e.support.people import PHONE
from tests.e2e.support.ramsch import RamschTable
from tests.e2e.support.series import (
    LIST_ROUTE,
    SHEET_ROUTE,
    game_list,
    game_sheet,
    listed_games,
    open_the_game,
    series_count,
    server_error,
    three_putters,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

# A point of the room outside the centred block, where a tap lands on the backdrop of the list.
BESIDE_THE_BLOCK = (4, 4)


@pytest.fixture
def played_out_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> RamschTable:
    """A Ramsch table whose first game is played out, so the series holds one game."""
    table = RamschTable(open_person, e2e_server, member_of, page_errors, PHONE)
    table.pass_all()
    table.play_out()
    return table


def test_the_block_of_the_first_game_says_nothing_is_finished_and_closes_on_escape(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = RamschTable(open_person, e2e_server, member_of, page_errors, PHONE)
    first = table.pages[1]

    series_count(first).click()

    expect(game_list(first).get_by_text(text(SOURCE_LANGUAGE, "table.seriesListEmpty"), exact=True)).to_be_visible()
    first.keyboard.press("Escape")
    expect(game_list(first)).not_to_be_visible()
    assert page_errors == []


def test_a_block_the_server_cannot_read_says_so_and_a_tap_beside_it_closes_it(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    # The browser logs the refused read as a console error; that refusal is the point of this test.
    table = RamschTable(open_person, e2e_server, member_of, page_errors, PHONE, console=False)
    first = table.pages[1]
    first.route(LIST_ROUTE, server_error)

    series_count(first).click()

    expect(game_list(first).get_by_text(text(SOURCE_LANGUAGE, "table.seriesListFailed"), exact=True)).to_be_visible()
    first.mouse.click(*BESIDE_THE_BLOCK)
    expect(game_list(first)).not_to_be_visible()
    assert page_errors == []


def test_the_way_back_returns_from_a_games_sheet_to_the_block_and_its_key_closes_it(
    played_out_table: RamschTable,
    page_errors: list[str],
) -> None:
    person = played_out_table.pages[1]
    sheet = open_the_game(person)

    sheet_back_key(person).click()

    expect(sheet).to_have_count(0)
    expect(listed_games(person)).to_have_count(1)
    block_close_key(person).click()
    expect(game_list(person)).not_to_be_visible()
    assert page_errors == []


def test_a_game_with_three_putters_names_every_putter_beside_the_skat(
    played_out_table: RamschTable,
    page_errors: list[str],
) -> None:
    person = played_out_table.pages[1]
    person.route(SHEET_ROUTE, three_putters)

    sheet = open_the_game(person)

    for name in played_out_table.names.values():
        put_by = text(SOURCE_LANGUAGE, "table.sheetPutBy", name=name)
        expect(sheet.get_by_role("img", name=put_by, exact=True)).to_have_count(1)
    assert page_errors == []


def test_only_a_game_played_in_a_bock_round_carries_the_bock_mark(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = BockRamschTable(open_person, e2e_server, member_of, page_errors, PHONE)
    table.pass_all()
    table.play_out()
    table.deal_the_next_hand()
    table.pass_all()
    table.play_out()
    person = table.pages[1]

    series_count(person).click()

    expect(listed_games(person)).to_have_count(2)
    expect(bock_marks(person)).to_have_count(1)
    assert page_errors == []


def test_the_block_writes_the_games_in_the_order_played_and_the_count_follows(
    played_out_table: RamschTable,
    page_errors: list[str],
) -> None:
    table = played_out_table
    table.ready_all()
    table.pass_all()
    table.play_out()
    person = table.pages[1]

    expect(series_count(person)).to_have_text(game_count(2))
    series_count(person).click()

    expect(listed_games(person)).to_have_count(2)
    listed_games(person).first.click()
    expect(game_sheet(person, 1)).to_be_visible()
    sheet_back_key(person).click()
    listed_games(person).last.click()
    expect(game_sheet(person, 2)).to_be_visible()
    assert page_errors == []
