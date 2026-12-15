from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.playing import TABLE_GIVE_UP_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of, reload_and_wait
from tests.e2e.support.early_end import (
    ACCEPT,
    NOTICE_MILLISECONDS,
    PLAY_ON,
    REFUSAL_DEAL,
    expect_no_answer_to_give,
    opponents,
    refuse_through_the_page,
    request,
)
from tests.e2e.support.hands import PlayingTable, playable_cards
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.result_card import result_card, result_chips, result_missed_line, result_stamp
from tests.e2e.support.series import game_list, listed_games, series_count

if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.e2e, REFUSAL_DEAL]

SCHNEIDER = text(SOURCE_LANGUAGE, "result.levelSchneider")
SCHWARZ = text(SOURCE_LANGUAGE, "result.levelSchwarz")
REFUSE_SCHNEIDER = text(SOURCE_LANGUAGE, "table.refuseDemands", level=SCHNEIDER)
REFUSE_SCHWARZ = text(SOURCE_LANGUAGE, "table.refuseDemands", level=SCHWARZ)
REFUSAL_DEMANDS_SCHNEIDER = text(SOURCE_LANGUAGE, "table.refusalDemands", level=SCHNEIDER)
DEMANDED_SCHNEIDER = text(SOURCE_LANGUAGE, "result.demandedSchneider")
ANNOUNCED_SCHNEIDER = text(SOURCE_LANGUAGE, "result.announcedSchneider")
GIVEN_UP_STAMP = text(SOURCE_LANGUAGE, "result.givenUp")


def refusal_notice(person: Page, declarer_name: str, level: str) -> Locator:
    """The notice that the declarer refused and now must reach `level`."""
    notice = text(SOURCE_LANGUAGE, "table.refusedDemands", name=declarer_name, level=level)
    return person.get_by_role("status").filter(has_text=notice.strip())


def expect_the_notice_on_every_page(table: PlayingTable, level: str) -> None:
    declarer_name = table.names[table.declarer_seat]
    for person in table.everyone:
        expect(refusal_notice(person, declarer_name, level)).to_be_visible()
        expect(request(person)).to_have_count(0)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_opponents_give_up_offers_the_declarer_a_refuse_key_that_names_the_level_and_every_other_viewer_the_line(
    deal_an_offer: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_offer(form_factor)
    asker, partner = opponents(table)
    declarer = table.pages[table.declarer_seat]

    expect(button_of(declarer, ACCEPT)).to_be_visible()
    expect(button_of(declarer, REFUSE_SCHNEIDER)).to_be_visible()
    expect(button_of(declarer, PLAY_ON)).to_have_count(0)
    expect(declarer.get_by_text(REFUSAL_DEMANDS_SCHNEIDER)).to_have_count(0)
    expect(playable_cards(declarer)).to_have_count(0)
    for person in (table.pages[asker], table.pages[partner], table.watcher):
        expect(person.get_by_text(REFUSAL_DEMANDS_SCHNEIDER)).to_be_visible()
        expect_no_answer_to_give(person, (ACCEPT, PLAY_ON, REFUSE_SCHNEIDER))
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_declarers_refusal_shows_every_page_the_notice_with_the_demanded_level_and_play_goes_on(
    deal_an_offer: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_offer(form_factor)

    refuse_through_the_page(table, REFUSE_SCHNEIDER)

    expect_the_notice_on_every_page(table, SCHNEIDER)
    for person in table.everyone:
        expect(result_card(person)).to_have_count(0)
        expect(refusal_notice(person, table.names[table.declarer_seat], SCHNEIDER)).to_have_count(
            0, timeout=3 * NOTICE_MILLISECONDS
        )
    assert page_errors == []


def test_a_reload_after_the_refusal_shows_no_notice(
    deal_an_offer: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_an_offer(PHONE)
    refuse_through_the_page(table, REFUSE_SCHNEIDER)
    expect_the_notice_on_every_page(table, SCHNEIDER)

    reload_and_wait(table.watcher)

    expect(refusal_notice(table.watcher, table.names[table.declarer_seat], SCHNEIDER)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_game_won_by_accepting_after_a_refusal_reads_schneider_pflicht_on_the_card_and_in_the_list(
    deal_an_offer: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_offer(form_factor, declarer_ahead=True)
    refuse_through_the_page(table, REFUSE_SCHNEIDER)
    expect_the_notice_on_every_page(table, SCHNEIDER)

    table.declaring.step(opponents(table)[1], TABLE_GIVE_UP_SUFFIX)
    declarer = table.pages[table.declarer_seat]
    expect(button_of(declarer, REFUSE_SCHWARZ)).to_be_visible()
    button_of(declarer, ACCEPT).click()

    for person in table.everyone:
        expect(result_card(person)).to_be_visible()
        expect(result_stamp(person)).to_contain_text(GIVEN_UP_STAMP)
        expect(result_chips(person).filter(has_text=DEMANDED_SCHNEIDER)).to_have_count(1)
        expect(result_chips(person).filter(has_text=ANNOUNCED_SCHNEIDER)).to_have_count(0)
        series_count(person).click()
        expect(listed_games(person).first).to_contain_text(DEMANDED_SCHNEIDER)
        expect(listed_games(person).first).not_to_contain_text(ANNOUNCED_SCHNEIDER)
        person.keyboard.press("Escape")
        expect(game_list(person)).not_to_be_visible()
    assert page_errors == []


def test_a_game_lost_at_the_demanded_level_reads_its_own_missed_line(
    deal_an_offer: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_an_offer(PHONE)
    refuse_through_the_page(table, REFUSE_SCHNEIDER)
    expect_the_notice_on_every_page(table, SCHNEIDER)

    table.play_until_the_declarer_takes_a_trick()

    missed = text(SOURCE_LANGUAGE, "result.missedDemandedSchneider")
    for person in table.everyone:
        expect(result_card(person)).to_be_visible()
        expect(result_missed_line(person)).to_have_text(missed)
    assert page_errors == []
