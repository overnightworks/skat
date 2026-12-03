from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.running_points import expect_the_bar, points_of
from tests.e2e.support.tables import open_new_table

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

CARDS_IN_A_TRICK = 3


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_plaque_counts_from_completed_tricks_for_the_players_and_a_watcher(
    deal_a_game: Callable[..., PlayingTable], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor, running_points=True)

    expect_the_bar(table, 0, 0)
    table.play_out(CARDS_IN_A_TRICK - 1)
    expect_the_bar(table, 0, 0)
    table.play_out(1)

    counted = table.playing()["running_points"]
    expect_the_bar(table, counted["declarer"], counted["opponents"])


def test_a_null_game_shows_no_bar(deal_a_game: Callable[..., PlayingTable]) -> None:
    table = deal_a_game(DESKTOP, game="null", running_points=True)

    for person in table.everyone:
        expect(person.get_by_text(text(SOURCE_LANGUAGE, "game.null"), exact=True)).to_be_visible()
        expect(points_of(person)).to_have_count(0)


def test_a_table_opened_without_the_switch_shows_no_bar(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    person = record_page_errors(open_person(username="anna", **DESKTOP), page_errors)

    open_new_table(person, e2e_server)

    expect(points_of(person)).to_have_count(0)
