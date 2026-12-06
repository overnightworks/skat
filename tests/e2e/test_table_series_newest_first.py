import re
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.passed_in_series import game_count
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.ramsch import RamschTable
from tests.e2e.support.series import game_list, listed_games, series_count

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

RAMSCH = text(SOURCE_LANGUAGE, "game.ramsch")


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_mark_counts_the_game_and_the_list_names_the_newest_game_first(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = RamschTable(open_person, e2e_server, member_of, page_errors, form_factor)
    for person in table.everyone:
        expect(series_count(person)).to_have_text(game_count(1))

    table.pass_all()
    table.play_out()
    table.ready_all()

    for person in table.everyone:
        expect(series_count(person)).to_have_text(game_count(2))
    table.pass_all()
    table.play_out()
    for person in table.everyone:
        series_count(person).click()
        # A row opens with the number of its game.
        expect(listed_games(person)).to_have_text([re.compile(r"^\s*2\D"), re.compile(r"^\s*1\D")])
        expect(listed_games(person).first).to_contain_text(RAMSCH)
        person.keyboard.press("Escape")
        expect(game_list(person)).not_to_be_visible()
    assert page_errors == []
