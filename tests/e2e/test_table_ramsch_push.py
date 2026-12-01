from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.engine.bidding import LOWEST_BID
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.pushing import TABLE_PUSHING_TAKE_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.declaring import button_of
from tests.e2e.support.hands import tap
from tests.e2e.support.passed_in_series import refuse
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.ramsch_stage import RamschStageTable, deal
from tests.e2e.support.series import game_list
from tests.e2e.support.server import AlwaysTheSameDeal, skat_on_new_database
from tests.e2e.support.table_menu import close_table_menu, menu_button

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

# Middlehand holds a jack among its twelve (its ten and the skat), so the locked jacks are always there to check.
DEAL_WITH_A_JACK_FOR_MIDDLEHAND = 2

TAKE_SKAT = text(SOURCE_LANGUAGE, "push.takeSkat")
PUSH = text(SOURCE_LANGUAGE, "table.push")
PUT_BACK = text(SOURCE_LANGUAGE, "declare.putBack")
COMMAND_FAILED = text(SOURCE_LANGUAGE, "declare.commandFailed")
GRAND_HAND = text(SOURCE_LANGUAGE, "push.grandHand")
GRAND_HAND_ASKED = text(SOURCE_LANGUAGE, "push.grandHandAsk")
GRAND_HAND_BID = text(SOURCE_LANGUAGE, "table.bidValue", value=str(LOWEST_BID))
KEYS = (TAKE_SKAT, PUSH, PUT_BACK, GRAND_HAND, GRAND_HAND_ASKED)
GRAND = text(SOURCE_LANGUAGE, "game.grand")
GIVE_UP = text(SOURCE_LANGUAGE, "table.giveUp")
SERIES_LIST = text(SOURCE_LANGUAGE, "table.seriesList")
GRAND_HAND_GAME = text(SOURCE_LANGUAGE, "game.handName", game=GRAND)
PRESSED = "aria-pressed"
CARDS_AFTER_A_TAKE = 12


@pytest.fixture(scope="module")
def e2e_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """This module's Skat, which deals every hand with a jack among middlehand's twelve."""
    with skat_on_new_database(
        tmp_path_factory, random_source=AlwaysTheSameDeal(DEAL_WITH_A_JACK_FOR_MIDDLEHAND)
    ) as server:
        yield server


def expect_no_key(person: Page) -> None:
    for name in KEYS:
        expect(button_of(person, name)).to_have_count(0)


def own_card_keys(person: Page) -> Locator:
    """The own cards a person may tap: to pick them for the skat, or to play them."""
    return old_surface.own_cards(person).get_by_role("button")


def expect_the_give_up_row(person: Page, *, offered: bool) -> None:
    """Whether the table's menu offers giving up; the menu is closed again, so that the table can be touched."""
    expect(menu_button(person, GIVE_UP)).to_have_count(int(offered))
    close_table_menu(person)


def jacks_in_the_hand_of(table: RamschStageTable, position: str) -> int:
    seat = table.seat_of(position)
    return sum(card["rank"] == "jack" for card in table.view(seat)["hand"]["own_cards"])


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_each_seat_on_turn_takes_or_pushes_on_the_page_and_puts_two_cards_back_with_the_jacks_locked(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, form_factor)
    forehand, middlehand, rearhand = (
        table.pages[table.seat_of(position)] for position in ("forehand", "middlehand", "rearhand")
    )

    expect(button_of(forehand, TAKE_SKAT)).to_be_enabled()
    expect(button_of(forehand, PUSH)).to_be_enabled()
    for person in (middlehand, rearhand, table.watcher):
        expect_no_key(person)

    version = table.view(table.seat_of("forehand"))["version"]
    button_of(forehand, PUSH).dblclick()

    expect(button_of(middlehand, TAKE_SKAT)).to_be_enabled()
    expect(button_of(middlehand, PUSH)).to_be_enabled()
    expect_no_key(forehand)
    assert table.view(table.seat_of("forehand"))["version"] == version + 1
    table.expect_the_turn_at("middlehand")

    button_of(middlehand, TAKE_SKAT).click()

    strip = own_card_keys(middlehand)
    expect(strip).to_have_count(CARDS_AFTER_A_TAKE)
    jacks = jacks_in_the_hand_of(table, "middlehand")
    assert jacks > 0
    expect(old_surface.own_cards(middlehand).get_by_role("button", disabled=True)).to_have_count(jacks)
    expect(button_of(middlehand, PUT_BACK)).to_be_disabled()
    allowed = [card for card in strip.all() if card.is_enabled()]
    assert len(allowed) == CARDS_AFTER_A_TAKE - jacks
    tap(allowed[0])
    expect(button_of(middlehand, PUT_BACK)).to_be_disabled()
    tap(allowed[1])
    expect(allowed[1]).to_have_attribute(PRESSED, "true")
    expect(button_of(middlehand, PUT_BACK)).to_be_enabled()
    button_of(middlehand, PUT_BACK).click()

    expect(button_of(rearhand, TAKE_SKAT)).to_be_enabled()
    expect(own_card_keys(middlehand)).to_have_count(0)
    table.expect_the_turn_at("rearhand")

    button_of(rearhand, PUSH).click()

    for person in table.everyone:
        expect_no_key(person)
    table.expect_the_turn_at("forehand")
    expect(own_card_keys(forehand).first).to_be_visible()


def play_to_the_result(table: RamschStageTable) -> None:
    """Each seat on turn plays its first legal card, until the hand's result is there."""
    while table.view(1)["result"] is None:
        for seat in table.sessions:
            legal = (table.view(seat)["hand"] or {}).get("playing", {}).get("legal_cards", [])
            if legal:
                table.step(seat, TABLE_CARD_SUFFIX, **legal[0])
                break


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_seat_on_turn_declares_a_grand_hand_with_a_second_tap_and_the_hand_plays_as_one_to_its_result_card(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, form_factor, grand_hand="allowed")
    forehand = table.pages[table.seat_of("forehand")]

    expect(button_of(forehand, GRAND_HAND)).to_be_enabled()
    for person in (*(table.pages[table.seat_of(position)] for position in ("middlehand", "rearhand")), table.watcher):
        expect_no_key(person)
    for person in table.everyone:
        expect_the_give_up_row(person, offered=False)

    button_of(forehand, GRAND_HAND).click()
    expect(button_of(forehand, GRAND_HAND_ASKED)).to_be_visible()
    old_surface.ramsch_plaque(forehand).click()
    expect(button_of(forehand, GRAND_HAND)).to_be_visible()
    expect(button_of(forehand, GRAND_HAND_ASKED)).to_have_count(0)
    assert table.view(table.seat_of("forehand"))["hand"]["pushing"] is not None

    button_of(forehand, GRAND_HAND).click()
    button_of(forehand, GRAND_HAND_ASKED).click()

    for person in table.everyone:
        expect(old_surface.ramsch_plaque(person)).to_have_count(0)
        expect_no_key(person)
        expect(person.get_by_text(GRAND_HAND_GAME, exact=True)).to_be_visible()
        expect(person.get_by_text(GRAND_HAND_BID, exact=True)).to_be_visible()
    for person in table.pages.values():
        expect_the_give_up_row(person, offered=True)
    expect_the_give_up_row(table.watcher, offered=False)

    play_to_the_result(table)

    assert table.view(table.seat_of("forehand"))["result"]["kind"] == "declared"
    for person in table.everyone:
        expect(old_surface.result_card(person)).to_contain_text(GRAND_HAND_GAME)
    # The list of the series names the game its declarer played.
    forehand.get_by_role("button", name=SERIES_LIST).click()
    expect(game_list(forehand)).to_contain_text(GRAND)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_table_that_does_not_allow_it_shows_no_grand_hand_key_to_the_seat_on_turn(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, form_factor)
    forehand = table.pages[table.seat_of("forehand")]

    expect(button_of(forehand, TAKE_SKAT)).to_be_enabled()
    expect(button_of(forehand, GRAND_HAND)).to_have_count(0)


def test_a_refused_step_shows_the_failure_and_leaves_the_keys_to_tap_again(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> None:
    # The browser logs the refused step as a console error; that refusal is the point of this test.
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE, console=False)
    forehand = table.pages[table.seat_of("forehand")]

    forehand.route(f"**{table.api_path}{TABLE_PUSHING_TAKE_SUFFIX}", refuse)
    button_of(forehand, TAKE_SKAT).click()

    expect(forehand.get_by_role("status").filter(has_text=COMMAND_FAILED)).to_be_visible()
    expect(button_of(forehand, TAKE_SKAT)).to_be_enabled()
    expect(button_of(forehand, PUSH)).to_be_enabled()
