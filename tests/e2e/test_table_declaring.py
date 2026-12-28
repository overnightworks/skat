from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from skat.web.declaring import (
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
)
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.deal import skat_cards_of
from tests.e2e.support.declaring import (
    ANNOUNCE,
    CARDS_AFTER_THE_TAKE,
    CARDS_IN_A_HAND,
    HAND,
    NULL_GAME,
    OUVERT_RUNG,
    PUT_BACK,
    SCHNEIDER,
    SCHWARZ,
    DeclaringTable,
    bid_value,
    button_of,
    expect_no_controls,
    hand_key,
    keys_of,
    reload_and_wait,
    take_key,
)
from tests.e2e.support.hands import PlayingTable, faces_of, own_card_keys, own_cards, strip_point, tap
from tests.e2e.support.looks import Look, look_of
from tests.e2e.support.motion import (
    CARRIED,
    SKAT_BACK,
    SLIDES,
    hold_what_starts_halfway,
    let_go_of_the_motion,
    motion_played,
    watch_the_motion,
)
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.result_card import result_card
from tests.e2e.support.tables import own_chair_of
from tests.e2e.support.turn_key import let_it_move
from tests.support.played_game import CARDS_IN_A_GAME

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
    return own_cards(person).get_by_role("button", pressed=True)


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

    expect(skat_cards_of(declarer)).to_have_count(2)
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(hand_key(declarer)).to_be_enabled()
    reload_and_wait(declarer)
    expect(take_key(declarer)).to_be_enabled()
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(declarer.get_by_text(BIDDING)).to_have_count(0)
    bid_plaque = bid_value(table.bid_value())
    expect(declarer.get_by_text(bid_plaque)).to_have_count(1)
    for onlooker in (*table.others, table.watcher):
        expect(onlooker.get_by_text(bid_plaque)).to_have_count(1)

    take_key(declarer).click()
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    assert table.skat() <= faces_of(declarer)
    expect(button_of(declarer, PUT_BACK)).to_be_disabled()

    pick_two_of_the_twelve(declarer)
    button_of(declarer, PUT_BACK).click()
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(declarer.get_by_text(bid_plaque)).to_have_count(1)
    expect(button_of(declarer, ANNOUNCE)).to_be_disabled()
    for name in keys_of(declarer).games:
        expect(button_of(declarer, name)).to_be_visible()
    for level in (SCHNEIDER, SCHWARZ, OUVERT_RUNG):
        expect(button_of(declarer, level)).to_have_count(0)

    reload_and_wait(declarer)
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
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


def expect_moved(person: Page, *pieces: str) -> None:
    """The new look has played a moment on each of `pieces` since `person` was watched; today's surface moves none."""
    moved = {piece["piece"] for piece in motion_played(person)}
    assert set(pieces) & moved == (set(pieces) if look_of(person) is Look.LAMPE else set())


def test_the_winner_takes_the_skat_puts_two_back_and_declares_on_pages_that_move(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str]
) -> None:
    table = deal_a_declaring_table(PHONE)
    declarer, onlooker = let_it_move(table.declarer), let_it_move(table.others[0])
    watch_the_motion(declarer)
    watch_the_motion(onlooker)

    take_key(declarer).click()
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    assert table.skat() <= faces_of(declarer)
    for person in (declarer, onlooker):
        expect(skat_cards_of(person)).to_have_count(0)
    expect_moved(declarer, SLIDES, CARRIED)

    cards = own_card_keys(declarer)
    tap(cards.nth(0))
    tap(cards.nth(1))
    button_of(declarer, PUT_BACK).click()
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    for person in (declarer, onlooker):
        expect(skat_cards_of(person)).to_have_count(2)
        expect_moved(person, SKAT_BACK)

    button_of(declarer, NULL_GAME).click()
    button_of(declarer, ANNOUNCE).click()
    expect_no_controls(declarer)
    assert table.declaring_as_the_declarer_sees_it()["declaration"]["game"] == "null"
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    assert page_errors == []


def test_a_card_that_still_flies_into_the_hand_is_tapped_where_it_comes_to_rest(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str]
) -> None:
    declarer = let_it_move(deal_a_declaring_table(PHONE).declarer)
    watch_the_motion(declarer)
    hold_what_starts_halfway(declarer)
    take_key(declarer).click()
    cards = own_card_keys(declarer)
    expect(cards).to_have_count(CARDS_AFTER_THE_TAKE)
    expect_moved(declarer, SLIDES, CARRIED)

    in_flight = [strip_point(card) for card in cards.all()]
    let_go_of_the_motion(declarer)

    assert in_flight == [pytest.approx(strip_point(card), abs=0.5) for card in cards.all()]
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_double_tap_on_each_step_sends_exactly_one_command(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)

    take_key(declarer).dblclick()
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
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
    take_key(declarer).click()

    expect(declarer.get_by_role("status").filter(has_text=COMMAND_FAILED)).to_be_visible()
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_reaches_and_works_every_card_and_game(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    take_key(declarer).focus()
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

    for name in keys_of(declarer).games:
        tile = button_of(declarer, name)
        tile.focus()
        declarer.keyboard.press("Enter")
        expect(tile).to_have_attribute(PRESSED, "true")
    button_of(declarer, ANNOUNCE).focus()
    declarer.keyboard.press("Enter")
    expect_no_controls(declarer)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_hand_panel_and_its_game_stay_through_a_new_view_and_give_way_to_a_take_elsewhere(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    hand_key(declarer).click()
    button_of(declarer, NULL_GAME).click()
    version = table.declaring_as_the_declarer_sees_it()
    reload_and_wait(table.others[0])
    expect(own_chair_of(table.others[0])).to_be_visible()
    assert table.declaring_as_the_declarer_sees_it() == version
    expect(button_of(declarer, NULL_GAME)).to_have_attribute(PRESSED, "true")
    expect(declarer.get_by_text(HAND, exact=True)).to_be_visible()
    expect(button_of(declarer, ANNOUNCE)).to_be_enabled()

    table.declare_through_the_api(action="take")
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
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
    hand_key(declaring.declarer).click()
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
        expect(result_card(person)).to_contain_text(grand_hand)
    assert table.result()["hand"] is True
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
    hand_key(declarer).click()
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
