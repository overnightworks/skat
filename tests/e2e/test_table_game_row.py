"""Declaring on the new look: one row of games, with only the chosen game's levels below it.

The tests of today's declaring stay in `test_table_declaring_rungs`; what both looks share is in `test_table_declaring`.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.declaring import TABLE_DECLARING_DECLARE_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe
from tests.e2e.support.deal import skat_cards_of
from tests.e2e.support.declaring import (
    ANNOUNCE,
    CARDS_IN_A_HAND,
    HAND,
    LAMPE_GAME_NAMES,
    NULL_GAME,
    NULL_OUVERT,
    OUVERT_RUNG,
    PUT_BACK,
    SCHNEIDER,
    SCHWARZ,
    DeclaringTable,
    button_of,
    expect_no_controls,
    hand_key,
    reload_and_wait,
    take_key,
)
from tests.e2e.support.hands import drawn_cards_of, own_card_keys, own_cards, tap
from tests.e2e.support.ouvert import LEVELS, expect_the_game_named, onlookers, tap_keys
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.server import AlwaysTheSameDeal

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator

PRESSED = "aria-pressed"
GRAND = text(SOURCE_LANGUAGE, "game.grand")
HERZ = text(SOURCE_LANGUAGE, "game.herz")
GRAND_OUVERT = text(SOURCE_LANGUAGE, "game.ouvertName", game=GRAND)
NULL_OUVERT_HAND = text(SOURCE_LANGUAGE, "game.ouvertHandName", game=NULL_GAME)
NULL_HAND = text(SOURCE_LANGUAGE, "game.handName", game=NULL_GAME)
TAP_A_GAME = text(SOURCE_LANGUAGE, "declare.tapAGame")
NO_LEVEL_AFTER_THE_TAKE = text(SOURCE_LANGUAGE, "declare.noLevelAfterTake")
# The declarer's hand holds two jacks, two Herz and two Karo cards besides them, so the order a game gives it is told.
DEAL_WITH_JACKS_AND_TWO_SUITS = 4
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skat_server(random_source=AlwaysTheSameDeal(DEAL_WITH_JACKS_AND_TWO_SUITS)),
]


def pressed(key: Locator, *, on: bool) -> None:
    expect(key).to_have_attribute(PRESSED, "true" if on else "false")


def expect_the_tray_clear_of_the_room(declarer: Page) -> None:
    """The header's lobby key and the own chair stay in the viewport while the tray stands."""
    lampe.expect_the_header_and_the_own_chair_in_the_viewport(declarer)
    lampe.expect_the_own_chair_in_view(declarer)


def expect_the_choice(declarer: Page) -> None:
    expect(take_key(declarer)).to_be_enabled()
    expect(hand_key(declarer)).to_be_enabled()
    expect(skat_cards_of(declarer)).to_have_count(2)
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)


def expect_the_game_row_without_a_level(declarer: Page) -> None:
    for name in LAMPE_GAME_NAMES:
        expect(button_of(declarer, name)).to_be_visible()
        pressed(button_of(declarer, name), on=False)
    expect(button_of(declarer, NULL_OUVERT)).to_have_count(0)
    for level in (HAND, *LEVELS):
        expect(button_of(declarer, level)).to_have_count(0)
    expect(declarer.get_by_text(TAP_A_GAME)).to_be_visible()
    expect(button_of(declarer, ANNOUNCE)).to_be_disabled()
    expect(take_key(declarer)).to_have_count(0)
    expect(hand_key(declarer)).to_have_count(0)


def expect_the_levels(declarer: Page, *offered: str) -> None:
    """Exactly these levels stand under the chosen game, Hand among them ticked and disabled."""
    for level in (HAND, *LEVELS):
        expect(button_of(declarer, level)).to_have_count(1 if level in offered else 0)
    if HAND in offered:
        pressed(button_of(declarer, HAND), on=True)
        expect(button_of(declarer, HAND)).to_be_disabled()


def put_the_skat_back_and_open_the_row(table: DeclaringTable) -> None:
    table.put_the_skat_back()
    expect(button_of(table.declarer, ANNOUNCE)).to_be_visible()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_hand_is_a_page_step_that_sends_nothing_survives_a_double_tap_and_returns_on_a_reload(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    expect_the_choice(declarer)
    expect_the_tray_clear_of_the_room(declarer)

    hand_key(declarer).dblclick()
    expect_the_game_row_without_a_level(declarer)
    expect_the_tray_clear_of_the_room(declarer)
    assert posts == []
    assert table.declaring_as_the_declarer_sees_it()["stage"] == "choosing"
    for onlooker in onlookers(table):
        expect_no_controls(onlooker)

    reload_and_wait(declarer)
    expect_the_choice(declarer)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize(
    ("game", "offered"),
    [
        pytest.param(HERZ, (HAND, SCHNEIDER, SCHWARZ, OUVERT_RUNG), id="a suit"),
        pytest.param(GRAND, (HAND, SCHNEIDER, SCHWARZ, OUVERT_RUNG), id="Grand"),
        pytest.param(NULL_GAME, (HAND, OUVERT_RUNG), id="Null"),
    ],
)
def test_a_game_under_hand_offers_hand_ticked_and_disabled_and_its_own_levels_unticked(
    deal_a_declaring_table: Callable[..., DeclaringTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
    game: str,
    offered: tuple[str, ...],
) -> None:
    declarer = deal_a_declaring_table(form_factor).declarer
    hand_key(declarer).click()
    button_of(declarer, game).click()

    pressed(button_of(declarer, game), on=True)
    expect_the_levels(declarer, *offered)
    for level in offered[1:]:
        pressed(button_of(declarer, level), on=False)
    expect(button_of(declarer, ANNOUNCE)).to_be_enabled()
    expect(declarer.get_by_text(TAP_A_GAME)).to_have_count(0)
    expect_the_tray_clear_of_the_room(declarer)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_tap_on_a_level_ticks_every_level_below_it_and_grand_ouvert_hand_goes_as_one_command(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    hand_key(declarer).click()
    button_of(declarer, GRAND).click()

    button_of(declarer, OUVERT_RUNG).click()
    for level in LEVELS:
        pressed(button_of(declarer, level), on=True)
    button_of(declarer, OUVERT_RUNG).click()
    pressed(button_of(declarer, OUVERT_RUNG), on=False)
    pressed(button_of(declarer, SCHWARZ), on=True)
    pressed(button_of(declarer, SCHNEIDER), on=True)
    button_of(declarer, SCHNEIDER).click()
    pressed(button_of(declarer, SCHNEIDER), on=True)
    pressed(button_of(declarer, SCHWARZ), on=False)
    button_of(declarer, SCHNEIDER).click()
    pressed(button_of(declarer, SCHNEIDER), on=False)

    button_of(declarer, OUVERT_RUNG).click()
    posts.clear()
    button_of(declarer, ANNOUNCE).dblclick()
    expect_no_controls(declarer)
    sent = [url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]
    assert len(sent) == 1
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "grand", "hand": True, "ouvert": True, "announcement": "schwarz"}
    for person in (declarer, *onlookers(table)):
        expect_the_game_named(person, GRAND_OUVERT)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_after_the_take_a_suit_and_grand_offer_no_level_and_null_ouvert_is_declared_with_one_command(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    put_the_skat_back_and_open_the_row(table)
    expect(declarer.get_by_text(TAP_A_GAME)).to_be_visible()

    for game in (HERZ, GRAND):
        button_of(declarer, game).click()
        expect(declarer.get_by_text(NO_LEVEL_AFTER_THE_TAKE)).to_be_visible()
        expect_the_levels(declarer)
    button_of(declarer, NULL_GAME).click()
    expect(declarer.get_by_text(NO_LEVEL_AFTER_THE_TAKE)).to_have_count(0)
    expect_the_levels(declarer, OUVERT_RUNG)
    expect_the_tray_clear_of_the_room(declarer)

    posts: list[str] = []
    declarer.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)
    button_of(declarer, OUVERT_RUNG).click()
    pressed(button_of(declarer, OUVERT_RUNG), on=True)
    button_of(declarer, ANNOUNCE).dblclick()
    expect_no_controls(declarer)
    assert len([url for url in posts if url.endswith(f"{table.api_path}{TABLE_DECLARING_DECLARE_SUFFIX}")]) == 1
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "null", "hand": False, "ouvert": True, "announcement": "none"}
    for person in (declarer, *onlookers(table)):
        expect_the_game_named(person, NULL_OUVERT)
        expect(person.get_by_text(NULL_OUVERT_HAND)).to_have_count(0)
        expect(person.get_by_text(NULL_HAND)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_another_game_clears_the_levels_and_null_hand_with_ouvert_is_declared_null_ouvert_hand(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    hand_key(declarer).click()
    tap_keys(declarer, HERZ, SCHWARZ)
    pressed(button_of(declarer, SCHNEIDER), on=True)
    button_of(declarer, GRAND).click()
    for level in LEVELS:
        pressed(button_of(declarer, level), on=False)
    pressed(button_of(declarer, HAND), on=True)

    tap_keys(declarer, NULL_GAME, OUVERT_RUNG)
    button_of(declarer, ANNOUNCE).click()
    expect_no_controls(declarer)
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "null", "hand": True, "ouvert": True, "announcement": "none"}
    for person in (declarer, *onlookers(table)):
        expect_the_game_named(person, NULL_OUVERT_HAND)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_reaches_hand_every_game_key_a_level_and_announce(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    hand_key(declarer).focus()
    declarer.keyboard.press("Enter")
    expect_the_game_row_without_a_level(declarer)

    for name in LAMPE_GAME_NAMES:
        key = button_of(declarer, name)
        key.focus()
        declarer.keyboard.press("Enter")
        pressed(key, on=True)
    level = button_of(declarer, SCHNEIDER)
    button_of(declarer, GRAND).focus()
    declarer.keyboard.press("Enter")
    level.focus()
    declarer.keyboard.press("Space")
    pressed(level, on=True)
    button_of(declarer, ANNOUNCE).focus()
    declarer.keyboard.press("Enter")
    expect_no_controls(declarer)
    assert table.declaring_as_the_declarer_sees_it()["declaration"]["hand"] is True
    assert page_errors == []


def hand_in_the_order_drawn(declarer: Page) -> list[tuple[str, str]]:
    return drawn_cards_of(own_cards(declarer))


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_tapped_game_sorts_the_hand_the_jacks_lead_after_herz_and_each_jack_stands_among_its_suit_after_null(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    declarer = deal_a_declaring_table(form_factor).declarer
    hand_key(declarer).click()

    button_of(declarer, HERZ).click()
    order = hand_in_the_order_drawn(declarer)
    jacks = [place for place, (_suit, rank) in enumerate(order) if rank == "jack"]
    assert len(jacks) >= 2
    assert jacks == list(range(len(jacks)))
    herz = [place for place, (suit, rank) in enumerate(order) if suit == "herz" and rank != "jack"]
    assert len(herz) >= 2
    assert herz == list(range(len(jacks), len(jacks) + len(herz)))

    button_of(declarer, NULL_GAME).click()
    in_null = hand_in_the_order_drawn(declarer)
    assert sorted(in_null) == sorted(order)
    for suit in {suit for suit, _rank in in_null}:
        places = [place for place, (each, _rank) in enumerate(in_null) if each == suit]
        assert places == list(range(places[0], places[0] + len(places)))
    assert [rank for _suit, rank in in_null[: len(jacks)]] != ["jack"] * len(jacks)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_picking_two_cards_for_the_skat_fills_the_dots_and_leaves_a_third_card_where_it_is(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    take_key(declarer).click()
    cards = own_card_keys(declarer)
    expect(cards).to_have_count(CARDS_IN_A_HAND + 2)
    expect(button_of(declarer, PUT_BACK)).to_be_disabled()
    expect_the_tray_clear_of_the_room(declarer)

    tap(cards.nth(0))
    tap(cards.nth(1))
    pressed(cards.nth(0), on=True)
    pressed(cards.nth(1), on=True)
    expect(button_of(declarer, PUT_BACK)).to_be_enabled()
    tap(cards.nth(2))
    pressed(cards.nth(2), on=False)
    assert page_errors == []
