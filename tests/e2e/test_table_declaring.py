from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from skat.engine.tricks import CARDS_IN_A_GAME
from skat.web.declaring import (
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
)
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.declaring import (
    ANNOUNCE,
    CARDS_AFTER_THE_TAKE,
    CARDS_IN_A_HAND,
    GAME_NAMES,
    HAND,
    NULL_GAME,
    OUVERT_RUNG,
    PUT_BACK,
    SCHNEIDER,
    SCHWARZ,
    TAKE_SKAT,
    DeclaringTable,
    bid_value,
    button_of,
    chooses,
    expect_no_controls,
    own_card_keys,
    reload_and_wait,
)
from tests.e2e.support.hands import PlayingTable, faces_of, tap
from tests.e2e.support.people import WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.e2e

ANNOUNCED_WORDS = {
    "schneider": text(SOURCE_LANGUAGE, "game.announcedSchneider"),
    "schwarz": text(SOURCE_LANGUAGE, "game.announcedSchwarz"),
}
COMMAND_FAILED = text(SOURCE_LANGUAGE, "declare.commandFailed")
BIDDING = text(SOURCE_LANGUAGE, "table.bidding")
NULL_HAND = text(SOURCE_LANGUAGE, "game.handName", game=NULL_GAME)
LEVEL_NAMES = {"schneider": SCHNEIDER, "schwarz": SCHWARZ, "ouvert": OUVERT_RUNG}
PRESSED = "aria-pressed"


def picked_cards(person: Page) -> Locator:
    return old_surface.own_cards(person).get_by_role("button", pressed=True)


def expect_no_announcement(person: Page) -> None:
    for word in ANNOUNCED_WORDS.values():
        expect(person.get_by_text(word)).to_have_count(0)


def pick_two_of_the_twelve(declarer: Page) -> None:
    """Picks the first two cards on the way through every rule of picking, with a reload after the first."""
    cards = own_card_keys(declarer)
    tap(cards.nth(0))
    expect(cards.nth(0)).to_have_attribute(PRESSED, "true")
    expect(button_of(declarer, PUT_BACK)).to_be_disabled()

    reload_and_wait(declarer)
    expect(own_card_keys(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect(picked_cards(declarer)).to_have_count(0)
    expect(button_of(declarer, PUT_BACK)).to_be_disabled()

    tap(cards.nth(0))
    tap(cards.nth(1))
    expect(cards.nth(0)).to_have_attribute(PRESSED, "true")
    expect(cards.nth(1)).to_have_attribute(PRESSED, "true")
    expect(button_of(declarer, PUT_BACK)).to_be_enabled()

    tap(cards.nth(2))
    expect(cards.nth(2)).to_have_attribute(PRESSED, "false")
    expect(picked_cards(declarer)).to_have_count(2)

    tap(cards.nth(1))
    expect(cards.nth(1)).to_have_attribute(PRESSED, "false")
    expect(button_of(declarer, PUT_BACK)).to_be_disabled()

    tap(cards.nth(1))


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_winner_takes_the_skat_puts_two_back_and_declares_with_a_reload_at_every_stage(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer

    expect(old_surface.skat_cards(declarer)).to_have_count(2)
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(button_of(declarer, HAND)).to_be_enabled()
    reload_and_wait(declarer)
    expect(button_of(declarer, TAKE_SKAT)).to_be_enabled()
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(declarer.get_by_text(BIDDING)).to_have_count(0)
    bid_plaque = bid_value(table.bid_value())
    expect(declarer.get_by_text(bid_plaque)).to_have_count(1)
    for onlooker in (*table.others, table.watcher):
        expect(onlooker.get_by_text(bid_plaque)).to_have_count(1)

    button_of(declarer, TAKE_SKAT).click()
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    assert table.skat() <= faces_of(declarer)
    expect(button_of(declarer, PUT_BACK)).to_be_disabled()

    pick_two_of_the_twelve(declarer)
    button_of(declarer, PUT_BACK).click()
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(declarer.get_by_text(bid_plaque)).to_have_count(1)
    expect(button_of(declarer, ANNOUNCE)).to_be_disabled()
    for name in GAME_NAMES:
        expect(button_of(declarer, name)).to_be_visible()
    for level in (SCHNEIDER, SCHWARZ, OUVERT_RUNG):
        expect(button_of(declarer, level)).to_have_count(0)

    reload_and_wait(declarer)
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(button_of(declarer, ANNOUNCE)).to_be_disabled()

    button_of(declarer, NULL_GAME).click()
    expect(button_of(declarer, NULL_GAME)).to_have_attribute(PRESSED, "true")
    expect(button_of(declarer, ANNOUNCE)).to_be_enabled()

    button_of(declarer, ANNOUNCE).click()
    expect_no_controls(declarer)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "null", "hand": False, "ouvert": False, "announcement": "none"}
    expect(declarer.get_by_text(NULL_GAME, exact=True)).to_be_visible()
    expect(declarer.get_by_text(NULL_HAND)).to_have_count(0)
    reload_and_wait(declarer)
    expect_no_controls(declarer)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_double_tap_on_each_step_sends_exactly_one_command(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)

    button_of(declarer, TAKE_SKAT).dblclick()
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    assert len([url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_TAKE_SUFFIX}")]) == 1

    cards = own_card_keys(declarer)
    tap(cards.nth(0))
    tap(cards.nth(1))
    posts.clear()
    button_of(declarer, PUT_BACK).dblclick()
    expect(button_of(declarer, ANNOUNCE)).to_be_visible()
    assert len([url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_PUT_BACK_SUFFIX}")]) == 1

    button_of(declarer, NULL_GAME).click()
    posts.clear()
    button_of(declarer, ANNOUNCE).dblclick()
    expect_no_controls(declarer)
    assert len([url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]) == 1
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_stale_page_shows_the_refusal_and_the_stream_corrects_it(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    # The browser logs the refused step as a console error; that refusal is the point of this test.
    table = deal_a_declaring_table(form_factor, console=False)
    declarer = table.declarer

    def take_through_the_api_first(route: Route) -> None:
        table.declare_through_the_api(action="take")
        route.continue_()

    declarer.route(f"**{table.api_path}{TABLE_DECLARING_TAKE_SUFFIX}", take_through_the_api_first)
    button_of(declarer, TAKE_SKAT).click()

    expect(declarer.get_by_role("status").filter(has_text=COMMAND_FAILED)).to_be_visible()
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_reaches_and_works_every_card_and_game(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    button_of(declarer, TAKE_SKAT).focus()
    declarer.keyboard.press("Enter")
    cards = own_card_keys(declarer)
    expect(cards).to_have_count(CARDS_AFTER_THE_TAKE)

    cards.first.focus()
    declarer.keyboard.press("Enter")
    expect(cards.first).to_have_attribute(PRESSED, "true")
    declarer.keyboard.press("Tab")
    expect(cards.nth(1)).to_be_focused()
    declarer.keyboard.press("Enter")
    expect(cards.nth(1)).to_have_attribute(PRESSED, "true")

    button_of(declarer, PUT_BACK).focus()
    declarer.keyboard.press("Enter")
    expect(button_of(declarer, ANNOUNCE)).to_be_visible()

    for name in GAME_NAMES:
        tile = button_of(declarer, name)
        tile.focus()
        declarer.keyboard.press("Enter")
        expect(tile).to_have_attribute(PRESSED, "true")
    button_of(declarer, ANNOUNCE).focus()
    declarer.keyboard.press("Enter")
    expect_no_controls(declarer)
    assert page_errors == []


HAND_GAMES = [("herz", "game.herz"), ("grand", "game.grand"), ("null", "game.null")]


def expect_the_choice(declarer: Page) -> None:
    expect(button_of(declarer, TAKE_SKAT)).to_be_enabled()
    expect(button_of(declarer, HAND)).to_be_enabled()
    expect(old_surface.skat_cards(declarer)).to_have_count(2)
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)


def expect_the_hand_panel(declarer: Page) -> None:
    for name in GAME_NAMES:
        expect(button_of(declarer, name)).to_be_visible()
    expect(declarer.get_by_text(HAND, exact=True)).to_be_visible()
    for level in (SCHNEIDER, SCHWARZ, OUVERT_RUNG):
        expect(button_of(declarer, level)).to_be_enabled()
        expect(button_of(declarer, level)).to_have_attribute(PRESSED, "false")
    expect(button_of(declarer, ANNOUNCE)).to_be_disabled()
    expect(button_of(declarer, TAKE_SKAT)).to_have_count(0)
    expect(button_of(declarer, HAND)).to_have_count(0)
    expect(old_surface.skat_cards(declarer)).to_have_count(2)
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize(("token", "word_key"), HAND_GAMES)
def test_the_declarer_declares_each_game_as_hand_after_a_page_step_and_a_reload_returns_to_the_choice(
    deal_a_declaring_table: Callable[..., DeclaringTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
    token: str,
    word_key: str,
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    expect_the_choice(declarer)

    button_of(declarer, HAND).click()
    expect_the_hand_panel(declarer)
    assert posts == []
    assert table.declaring_as_the_declarer_sees_it()["stage"] == "choosing"
    for onlooker in (*table.others, table.watcher):
        expect_no_controls(onlooker)
        expect(onlooker.get_by_text(chooses(table.name_of_the_declarer()))).to_be_visible()

    reload_and_wait(declarer)
    expect_the_choice(declarer)
    assert table.declaring_as_the_declarer_sees_it()["stage"] == "choosing"

    button_of(declarer, HAND).click()
    button_of(declarer, text(SOURCE_LANGUAGE, word_key)).click()
    expect(button_of(declarer, ANNOUNCE)).to_be_enabled()
    button_of(declarer, ANNOUNCE).click()
    expect_no_controls(declarer)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": token, "hand": True, "ouvert": False, "announcement": "none"}
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_double_tap_on_hand_sends_nothing_and_on_announce_exactly_one_command(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)

    button_of(declarer, HAND).dblclick()
    expect_the_hand_panel(declarer)
    assert posts == []

    button_of(declarer, NULL_GAME).click()
    button_of(declarer, ANNOUNCE).dblclick()
    expect_no_controls(declarer)
    assert len([url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]) == 1
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_reaches_and_works_hand_every_game_and_announce(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    button_of(declarer, HAND).focus()
    declarer.keyboard.press("Enter")
    expect_the_hand_panel(declarer)

    for name in GAME_NAMES:
        tile = button_of(declarer, name)
        tile.focus()
        declarer.keyboard.press("Enter")
        expect(tile).to_have_attribute(PRESSED, "true")
    button_of(declarer, ANNOUNCE).focus()
    declarer.keyboard.press("Enter")
    expect_no_controls(declarer)
    assert table.declaring_as_the_declarer_sees_it()["declaration"]["hand"] is True
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_hand_panel_and_its_game_stay_through_a_new_view_and_give_way_to_a_take_elsewhere(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    button_of(declarer, HAND).click()
    button_of(declarer, NULL_GAME).click()
    version = table.declaring_as_the_declarer_sees_it()
    reload_and_wait(table.others[0])
    expect(old_surface.own_chair(table.others[0])).to_be_visible()
    assert table.declaring_as_the_declarer_sees_it() == version
    expect(button_of(declarer, NULL_GAME)).to_have_attribute(PRESSED, "true")
    expect(declarer.get_by_text(HAND, exact=True)).to_be_visible()
    expect(button_of(declarer, ANNOUNCE)).to_be_enabled()

    table.declare_through_the_api(action="take")
    expect(old_surface.own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect(button_of(declarer, PUT_BACK)).to_be_visible()
    expect(declarer.get_by_text(HAND, exact=True)).to_have_count(0)
    expect(button_of(declarer, SCHNEIDER)).to_have_count(0)
    expect(button_of(declarer, SCHWARZ)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_grand_hand_game_is_named_on_every_plaque_and_result_card(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    declaring = deal_a_declaring_table(form_factor)
    button_of(declaring.declarer, HAND).click()
    button_of(declaring.declarer, text(SOURCE_LANGUAGE, "game.grand")).click()
    button_of(declaring.declarer, ANNOUNCE).click()
    expect_no_controls(declaring.declarer)
    table = PlayingTable(declaring, None)

    grand_hand = text(SOURCE_LANGUAGE, "game.handName", game=text(SOURCE_LANGUAGE, "game.grand"))
    for person in table.everyone:
        expect(person.get_by_text(grand_hand, exact=True)).to_be_visible()
        expect_no_announcement(person)
    assert table.declaring.declaring_as_the_declarer_sees_it()["declaration"]["hand"] is True
    table.play_out(CARDS_IN_A_GAME)
    for person in table.everyone:
        expect(old_surface.result_card(person)).to_contain_text(grand_hand)
    assert table.result()["hand"] is True
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_ladder_offers_one_level_at_a_time_and_a_reload_returns_to_the_choice(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    declarer = deal_a_declaring_table(form_factor).declarer
    button_of(declarer, HAND).click()
    expect_the_hand_panel(declarer)

    button_of(declarer, SCHNEIDER).click()
    expect(button_of(declarer, SCHNEIDER)).to_have_attribute(PRESSED, "true")
    button_of(declarer, SCHWARZ).click()
    expect(button_of(declarer, SCHNEIDER)).to_have_attribute(PRESSED, "false")
    expect(button_of(declarer, SCHWARZ)).to_have_attribute(PRESSED, "true")
    button_of(declarer, SCHWARZ).click()
    expect(button_of(declarer, SCHWARZ)).to_have_attribute(PRESSED, "false")

    button_of(declarer, SCHNEIDER).click()
    reload_and_wait(declarer)
    expect_the_choice(declarer)
    button_of(declarer, HAND).click()
    expect_the_hand_panel(declarer)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_last_tap_on_a_level_clears_it_and_the_game_declares_without_an_announcement(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    button_of(declarer, HAND).click()
    for level in (SCHNEIDER, SCHWARZ, SCHWARZ):
        button_of(declarer, level).click()
    button_of(declarer, text(SOURCE_LANGUAGE, "game.herz")).click()
    button_of(declarer, ANNOUNCE).click()
    expect_no_controls(declarer)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "herz", "hand": True, "ouvert": False, "announcement": "none"}
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_choosing_null_hides_the_levels_and_declares_null_hand_without_an_announcement(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    button_of(declarer, HAND).click()
    button_of(declarer, SCHWARZ).click()
    button_of(declarer, NULL_GAME).click()
    for level in (SCHNEIDER, SCHWARZ, OUVERT_RUNG):
        expect(button_of(declarer, level)).to_have_count(0)
    button_of(declarer, text(SOURCE_LANGUAGE, "game.grand")).click()
    expect(button_of(declarer, SCHWARZ)).to_have_attribute(PRESSED, "false")
    button_of(declarer, NULL_GAME).click()
    button_of(declarer, ANNOUNCE).click()
    expect_no_controls(declarer)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "null", "hand": True, "ouvert": False, "announcement": "none"}
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize(
    ("token", "word_key", "level"), [("herz", "game.herz", "schneider"), ("grand", "game.grand", "schwarz")]
)
def test_an_announced_hand_game_is_stored_with_one_command_and_every_plaque_names_it(
    deal_a_declaring_table: Callable[..., DeclaringTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
    token: str,
    word_key: str,
    level: str,
) -> None:
    declaring = deal_a_declaring_table(form_factor)
    declarer = declaring.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    button_of(declarer, HAND).click()
    button_of(declarer, text(SOURCE_LANGUAGE, word_key)).click()
    button_of(declarer, LEVEL_NAMES[level]).click()
    button_of(declarer, ANNOUNCE).dblclick()
    expect_no_controls(declarer)
    assert len([url for url in posts if url.endswith(f"{declaring.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]) == 1
    declaration = declaring.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": token, "hand": True, "ouvert": False, "announcement": level}
    table = PlayingTable(declaring, None)

    reload_and_wait(declarer)
    for person in table.everyone:
        expect(
            person.get_by_text(text(SOURCE_LANGUAGE, "game.handName", game=text(SOURCE_LANGUAGE, word_key)))
        ).to_be_visible()
        expect(person.get_by_text(ANNOUNCED_WORDS[level], exact=True)).to_be_visible()
    assert page_errors == []
