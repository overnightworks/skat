"""A seated person's „immer weiter“ switch on the new look's result card: while it is on, the chair counts as having
tapped „Weiter“ for every result, so the next deal waits for the others alone; off brings the key back.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from tests.e2e.support.declaring import CARDS_IN_A_HAND
from tests.e2e.support.lampe import always_switch, own_cards, ready_marks, result_card, weiter_key
from tests.e2e.support.people import PHONE, WIDTHS
from tests.support.played_game import CARDS_IN_A_GAME

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e


def first_defender(table: PlayingTable) -> int:
    return next(seat for seat in table.names if seat != table.declarer_seat)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_next_deal_waits_only_for_the_others_while_the_switch_is_on(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_a_game(form_factor)
    table.play_out(CARDS_IN_A_GAME)
    keen = first_defender(table)
    others = [seat for seat in table.names if seat != keen]
    expect(always_switch(table.pages[keen])).not_to_be_checked()

    always_switch(table.pages[keen]).check()

    expect(always_switch(table.pages[keen])).to_be_checked()
    expect(weiter_key(table.pages[keen])).to_have_count(0)
    for person in table.everyone:
        expect(ready_marks(person, keen)).to_have_count(1)
    weiter_key(table.pages[others[0]]).click()
    expect(ready_marks(table.watcher, others[0])).to_have_count(1)
    expect(result_card(table.watcher)).to_have_count(1)
    weiter_key(table.pages[others[1]]).click()
    for person in table.everyone:
        expect(result_card(person)).to_have_count(0)
    for person in table.pages.values():
        expect(own_cards(person)).to_have_count(CARDS_IN_A_HAND)
    assert page_errors == []


def test_turning_the_switch_off_brings_the_weiter_key_back_and_the_word_survives_a_reload(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(CARDS_IN_A_GAME)
    person = table.pages[first_defender(table)]
    always_switch(person).check()
    expect(weiter_key(person)).to_have_count(0)

    person.reload()

    expect(always_switch(person)).to_be_checked()
    always_switch(person).uncheck()
    expect(always_switch(person)).not_to_be_checked()
    expect(weiter_key(person)).to_be_visible()
    for each in table.everyone:
        expect(ready_marks(each)).to_have_count(0)
    assert page_errors == []


def test_a_watcher_is_offered_no_switch(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(CARDS_IN_A_GAME)

    expect(result_card(table.watcher)).to_have_count(1)
    expect(always_switch(table.watcher)).to_have_count(0)
    assert page_errors == []
