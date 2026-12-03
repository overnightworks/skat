"""Today's way to declare: Hand's levels before the game, one level at a time, and the Null ouvert tile.

The new look declares from one row of games (`test_table_game_row`), and these tests end with today's surface.
"""

import json
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.declaring import TABLE_DECLARING_DECLARE_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.declaring import (
    ANNOUNCE,
    CARDS_IN_A_HAND,
    GAME_NAMES,
    HAND,
    NULL_GAME,
    NULL_OUVERT,
    OUVERT_RUNG,
    PUT_BACK,
    SCHNEIDER,
    SCHWARZ,
    TAKE_SKAT,
    DeclaringTable,
    button_of,
    chooses,
    expect_no_controls,
    reload_and_wait,
)
from tests.e2e.support.hands import PlayingTable, faces_of, open_cards, own_cards
from tests.e2e.support.ouvert import (
    LEVELS,
    OPEN_TAG,
    declarer_chair,
    expect_no_levels,
    expect_open_cards_without_the_skat,
    expect_the_game_named,
    onlookers,
    open_tag,
    tap_keys,
    the_view,
)
from tests.e2e.support.people import WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.e2e

PRESSED = "aria-pressed"
GRAND = text(SOURCE_LANGUAGE, "game.grand")
NULL_OUVERT_HAND = text(SOURCE_LANGUAGE, "game.ouvertHandName", game=NULL_GAME)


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
def test_null_ouvert_after_the_take_is_offered_without_levels_and_declared_with_one_command(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    button_of(declarer, TAKE_SKAT).click()
    cards = own_cards(declarer).locator("button")
    expect(cards).to_have_count(CARDS_IN_A_HAND + 2)
    taken = faces_of(own_cards(declarer))
    for index in range(2):
        cards.nth(index).click(position={"x": 8, "y": 40})
    button_of(declarer, PUT_BACK).click()

    expect(button_of(declarer, NULL_OUVERT)).to_be_visible()
    expect_no_levels(declarer)
    reload_and_wait(declarer)
    expect(button_of(declarer, NULL_OUVERT)).to_have_attribute(PRESSED, "false")
    expect(button_of(declarer, ANNOUNCE)).to_be_disabled()

    button_of(declarer, NULL_OUVERT).click()
    expect(button_of(declarer, NULL_OUVERT)).to_have_attribute(PRESSED, "true")
    posts.clear()
    button_of(declarer, ANNOUNCE).dblclick()
    expect(open_tag(declarer)).to_contain_text(OPEN_TAG)
    sent = [url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]
    assert len(sent) == 1
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "null", "hand": False, "ouvert": True, "announcement": "none"}
    cards_put_back = taken - {
        (card["suit"], card["rank"]) for card in the_view(table, table.declarer_seat)["hand"]["own_cards"]
    }
    assert len(cards_put_back) == 2
    expect_open_cards_without_the_skat(table, cards_put_back)
    for person in (*onlookers(table), declarer):
        reload_and_wait(person)
        expect_the_game_named(person, NULL_OUVERT)
    expect_open_cards_without_the_skat(table, cards_put_back)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_null_ouvert_in_the_hand_panel_hides_the_levels_and_is_named_null_ouvert_hand(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    skat = table.skat()
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    button_of(declarer, HAND).click()
    expect(button_of(declarer, OUVERT_RUNG)).to_be_visible()
    tap_keys(declarer, SCHWARZ, OUVERT_RUNG, NULL_OUVERT)
    expect_no_levels(declarer)
    assert posts == []

    button_of(declarer, ANNOUNCE).click()
    expect(open_tag(declarer)).to_contain_text(OPEN_TAG)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "null", "hand": True, "ouvert": True, "announcement": "none"}
    for person in (*onlookers(table), declarer):
        expect_the_game_named(person, NULL_OUVERT_HAND)
        reload_and_wait(person)
        expect_the_game_named(person, NULL_OUVERT_HAND)
    for person in onlookers(table):
        assert not faces_of(person) & skat
        expect(open_cards(declarer_chair(person, table))).to_have_count(CARDS_IN_A_HAND)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize(("game", "word_key"), [("herz", "game.herz"), ("grand", "game.grand")])
def test_the_ouvert_rung_releases_a_level_and_declares_an_ouvert_game_named_without_an_announcement(
    deal_a_declaring_table: Callable[..., DeclaringTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
    game: str,
    word_key: str,
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[tuple[str, str | None]] = []
    declarer.on(
        "request", lambda request: posts.append((request.url, request.post_data)) if request.method == "POST" else None
    )
    tap_keys(declarer, HAND, text(SOURCE_LANGUAGE, word_key), SCHNEIDER, OUVERT_RUNG)
    expect(button_of(declarer, OUVERT_RUNG)).to_have_attribute(PRESSED, "true")
    expect(button_of(declarer, SCHNEIDER)).to_have_attribute(PRESSED, "false")
    assert posts == []
    button_of(declarer, ANNOUNCE).dblclick()
    expect(open_tag(declarer)).to_contain_text(OPEN_TAG)

    sent = [body for url, body in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]
    assert len(sent) == 1
    body = json.loads(sent[0] or "")
    assert body["ouvert"] is True
    assert body["announcement"] == "none"
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": game, "hand": True, "ouvert": True, "announcement": "schwarz"}
    playing = PlayingTable(table, None)
    ouvert_name = text(SOURCE_LANGUAGE, "game.ouvertName", game=text(SOURCE_LANGUAGE, word_key))
    for person in playing.everyone:
        expect_the_game_named(person, ouvert_name)
    reload_and_wait(table.watcher)
    expect_the_game_named(table.watcher, ouvert_name)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_ouvert_rung_clears_on_a_second_tap_and_the_levels_return_after_null(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    tap_keys(declarer, HAND, GRAND, OUVERT_RUNG, OUVERT_RUNG)
    expect(button_of(declarer, OUVERT_RUNG)).to_have_attribute(PRESSED, "false")
    tap_keys(declarer, OUVERT_RUNG, NULL_GAME)
    expect_no_levels(declarer)
    button_of(declarer, GRAND).click()
    for level in LEVELS:
        expect(button_of(declarer, level)).to_have_attribute(PRESSED, "false")

    button_of(declarer, OUVERT_RUNG).click()
    reload_and_wait(declarer)
    expect(button_of(declarer, TAKE_SKAT)).to_be_enabled()
    tap_keys(declarer, HAND, NULL_OUVERT)
    reload_and_wait(declarer)
    expect(button_of(declarer, TAKE_SKAT)).to_be_enabled()
    tap_keys(declarer, HAND, GRAND, OUVERT_RUNG, ANNOUNCE)
    expect(open_tag(declarer)).to_contain_text(OPEN_TAG)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "grand", "hand": True, "ouvert": True, "announcement": "schwarz"}
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_reaches_the_ouvert_rung_and_the_null_ouvert_tile(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    declarer = deal_a_declaring_table(form_factor).declarer
    button_of(declarer, HAND).focus()
    declarer.keyboard.press("Enter")
    for name in (NULL_OUVERT, GRAND, OUVERT_RUNG):
        control = button_of(declarer, name)
        control.focus()
        declarer.keyboard.press("Space")
        expect(control).to_have_attribute(PRESSED, "true")
    assert page_errors == []
