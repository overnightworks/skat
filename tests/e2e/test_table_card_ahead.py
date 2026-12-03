"""A card chosen ahead on the new look „Unter der Lampe“: off turn a tap marks a card and a second tap takes it back,
and the marked card falls by itself, as one command, once the viewer is on turn and the rules let it go.

The module runs on `lampe` alone, the one look that draws `CARD_AHEAD`.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import CARDS_IN_A_HAND, reload_and_wait
from tests.e2e.support.hands import (
    PlayingTable,
    WireCard,
    card_in_hand,
    card_posts,
    faces_of,
    felt_cards,
    own_cards,
    tap,
)
from tests.e2e.support.lampe import expect_the_header_and_the_own_chair_in_the_viewport, expect_the_own_chair_in_view
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.tables import expect_the_turn_at, failure_note

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.e2e

AHEAD_LINE = text(SOURCE_LANGUAGE, "play.aheadLine")
AHEAD_TAG = text(SOURCE_LANGUAGE, "play.aheadTag")
NOT_ALLOWED = text(SOURCE_LANGUAGE, "play.aheadNotAllowed", reason="").strip()
SUIT_TO_FOLLOW = text(SOURCE_LANGUAGE, "play.followSuit", suit="").strip()


def marked_card(person: Page) -> Locator:
    """The card chosen ahead: the own hand's one key that is pressed."""
    return person.get_by_role("button", pressed=True)


def expect_the_mark_on(person: Page, card: WireCard) -> None:
    expect(marked_card(person)).to_have_count(1)
    assert faces_of(marked_card(person)) == {card}


def expect_on_the_felt(table: PlayingTable, laid: set[WireCard]) -> None:
    """Every viewer, the watcher included, sees exactly these cards on the felt."""
    for person in table.everyone:
        expect(felt_cards(person)).to_have_count(len(laid))
        assert faces_of(felt_cards(person)) == laid


def lead_and_follow_candidates(table: PlayingTable) -> tuple[WireCard, set[WireCard], set[WireCard]]:
    """The forehand's lead the middlehand must follow, the middlehand's cards that follow it and those that do not."""
    middlehand_seat = table.seat_at["middlehand"]
    lead = table.a_lead_the_middlehand_must_follow()
    following = table.cards_that_follow(middlehand_seat, lead)
    return lead, following, set(table.own_cards(middlehand_seat)) - following


@pytest.mark.parametrize("form_factor", [PHONE])
def test_a_card_tapped_off_turn_is_marked_moved_and_taken_back_and_nothing_is_sent(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    middlehand = table.pages[table.seat_at["middlehand"]]
    posts = card_posts(middlehand)
    first, second = sorted(table.own_cards(table.seat_at["middlehand"]))[:2]
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND)
    expect(marked_card(middlehand)).to_have_count(0)

    tap(card_in_hand(middlehand, first))
    expect_the_mark_on(middlehand, first)
    expect(middlehand.get_by_text(AHEAD_LINE, exact=True)).to_be_visible()

    tap(card_in_hand(middlehand, second))
    expect_the_mark_on(middlehand, second)

    tap(card_in_hand(middlehand, second))
    expect(marked_card(middlehand)).to_have_count(0)
    expect(middlehand.get_by_text(AHEAD_LINE, exact=True)).to_have_count(0)
    assert posts == []
    assert page_errors == []


@pytest.mark.parametrize("form_factor", [PHONE])
def test_a_marked_card_carries_its_tag(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    middlehand = table.pages[table.seat_at["middlehand"]]
    card = sorted(table.own_cards(table.seat_at["middlehand"]))[0]

    tap(card_in_hand(middlehand, card))

    expect(card_in_hand(middlehand, card).get_by_text(AHEAD_TAG, exact=True)).to_have_count(1)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", [PHONE])
def test_a_marked_card_that_follows_falls_once_the_lead_is_played_and_every_page_shows_it(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    middlehand_seat = table.seat_at["middlehand"]
    middlehand = table.pages[middlehand_seat]
    posts = card_posts(middlehand)
    lead, following, _ = lead_and_follow_candidates(table)
    card = sorted(following)[0]
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND)
    tap(card_in_hand(middlehand, card))
    expect_the_mark_on(middlehand, card)

    table.play_through_the_api(lead)

    expect_on_the_felt(table, {lead, card})
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND - 1)
    expect(marked_card(middlehand)).to_have_count(0)
    assert len(posts) == 1
    assert page_errors == []


@pytest.mark.parametrize("form_factor", [PHONE])
def test_a_marked_card_that_does_not_follow_is_dropped_and_the_viewer_plays_by_hand(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    middlehand_seat = table.seat_at["middlehand"]
    middlehand = table.pages[middlehand_seat]
    posts = card_posts(middlehand)
    lead, following, others = lead_and_follow_candidates(table)
    refused = sorted(others)[0]
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND)
    tap(card_in_hand(middlehand, refused))
    expect_the_mark_on(middlehand, refused)

    table.play_through_the_api(lead)

    expect(failure_note(middlehand, NOT_ALLOWED)).to_contain_text(SUIT_TO_FOLLOW)
    expect(marked_card(middlehand)).to_have_count(0)
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND)
    assert posts == []

    follow = sorted(following)[0]
    tap(card_in_hand(middlehand, follow))
    tap(card_in_hand(middlehand, follow))
    expect_on_the_felt(table, {lead, follow})
    assert len(posts) == 1
    assert page_errors == []


@pytest.mark.parametrize("form_factor", [PHONE])
def test_a_reload_forgets_the_marked_card(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    middlehand_seat = table.seat_at["middlehand"]
    middlehand = table.pages[middlehand_seat]
    posts = card_posts(middlehand)
    lead, following, _ = lead_and_follow_candidates(table)
    tap(card_in_hand(middlehand, sorted(following)[0]))
    expect(marked_card(middlehand)).to_have_count(1)

    reload_and_wait(middlehand)
    table.play_through_the_api(lead)

    expect_the_turn_at(middlehand, middlehand_seat)
    expect_on_the_felt(table, {lead})
    expect(marked_card(middlehand)).to_have_count(0)
    assert posts == []
    assert page_errors == []


@pytest.mark.parametrize("form_factor", [PHONE])
def test_a_watcher_has_no_card_keys(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)

    expect(own_cards(table.watcher)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_own_chair_and_the_lobby_key_stay_in_view_while_a_card_is_marked(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    middlehand = table.pages[table.seat_at["middlehand"]]
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND)

    tap(card_in_hand(middlehand, sorted(table.own_cards(table.seat_at["middlehand"]))[0]))

    expect(marked_card(middlehand)).to_have_count(1)
    expect_the_own_chair_in_view(middlehand)
    expect_the_header_and_the_own_chair_in_the_viewport(middlehand)
    assert page_errors == []
