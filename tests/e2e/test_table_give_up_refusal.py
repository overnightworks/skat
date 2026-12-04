from typing import TYPE_CHECKING, Any, ClassVar

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.web.playing import TABLE_GIVE_UP_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import AuctionCall, DeclaringTable, bids, button_of, passes, reload_and_wait
from tests.e2e.support.early_end import (
    ACCEPT,
    CARDS_AFTER_TWO_TRICKS,
    NOTICE_MILLISECONDS,
    PLAY_ON,
    expect_no_answer_to_give,
    expect_the_page_to_show_every_card_played,
    opponents,
    request,
)
from tests.e2e.support.hands import PlayingTable, playable_cards
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.result_card import result_card, result_chips, result_missed_line, result_stamp
from tests.e2e.support.series import game_list, listed_games, series_count
from tests.e2e.support.server import AlwaysTheSameDeal

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


# With the declarer's strongest cards played, neither opponent has taken a trick of this deal after two tricks, so both
# Schneider and then Schwarz are still to demand.
DEAL_WITH_SCHNEIDER_AND_SCHWARZ_STILL_OPEN_AFTER_TWO_TRICKS = 0
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skat_server(
        random_source=AlwaysTheSameDeal(DEAL_WITH_SCHNEIDER_AND_SCHWARZ_STILL_OPEN_AFTER_TWO_TRICKS)
    ),
]

SCHNEIDER = text(SOURCE_LANGUAGE, "result.levelSchneider")
SCHWARZ = text(SOURCE_LANGUAGE, "result.levelSchwarz")
REFUSE_SCHNEIDER = text(SOURCE_LANGUAGE, "table.refuseDemands", level=SCHNEIDER)
REFUSE_SCHWARZ = text(SOURCE_LANGUAGE, "table.refuseDemands", level=SCHWARZ)
REFUSAL_DEMANDS_SCHNEIDER = text(SOURCE_LANGUAGE, "table.refusalDemands", level=SCHNEIDER)
DEMANDED_SCHNEIDER = text(SOURCE_LANGUAGE, "result.demandedSchneider")
ANNOUNCED_SCHNEIDER = text(SOURCE_LANGUAGE, "result.announcedSchneider")
GIVEN_UP_STAMP = text(SOURCE_LANGUAGE, "result.givenUp")


class RefusingTable(DeclaringTable):
    """A table opened through the API whose special rule lets the declarer refuse an opponents' give-up. The middlehand
    bids the lowest value, so the game declared lies above it and no give-up is lost for overbidding.
    """

    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        passes("forehand"),
        passes("rearhand"),
    )
    options: ClassVar[Mapping[str, object]] = {"give_up": {"refusing_costs_schneider": True}}


@pytest.fixture
def deal_an_offer(deal_a_game: Callable[..., PlayingTable]) -> Callable[..., PlayingTable]:
    """A declared game after two tricks at a table whose declarer may refuse, at which an opponent gave up through the
    API, so every page shows the offer."""

    def deal(form_factor: dict[str, Any], *, declarer_ahead: bool = False) -> PlayingTable:
        table = deal_a_game(form_factor, declaring=RefusingTable)
        if declarer_ahead:
            table.play_until_the_declarer_takes_a_trick(at_most=CARDS_AFTER_TWO_TRICKS)
        else:
            table.play_out(CARDS_AFTER_TWO_TRICKS)
        expect_the_page_to_show_every_card_played(table.pages[table.declarer_seat], CARDS_AFTER_TWO_TRICKS)
        table.declaring.step(opponents(table)[0], TABLE_GIVE_UP_SUFFIX)
        for person in table.everyone:
            expect(request(person)).to_be_visible()
        return table

    return deal


def refusal_notice(person: Page, declarer_name: str, level: str) -> Locator:
    """The notice that the declarer refused and now must reach `level`."""
    notice = text(SOURCE_LANGUAGE, "table.refusedDemands", name=declarer_name, level=level)
    return person.get_by_role("status").filter(has_text=notice.strip())


def refuse_through_the_page(table: PlayingTable, level_key: str) -> None:
    button_of(table.pages[table.declarer_seat], level_key).click()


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
