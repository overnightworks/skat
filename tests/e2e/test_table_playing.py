from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from skat.engine.tricks import CARDS_IN_A_GAME
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import reload_and_wait
from tests.e2e.support.hands import (
    PlayingTable,
    Pointer,
    WireCard,
    card_faces_of,
    card_in_hand,
    card_posts,
    faces_of,
    felt_cards,
    height_of,
    own_cards,
    pile_of,
    pile_tricks_of,
    plaque_of,
    strip_of,
    strip_point,
    tap,
)
from tests.e2e.support.looks import Look, look_of
from tests.e2e.support.people import DESKTOP, PHONE, SMALL_PHONE, WIDTHS
from tests.e2e.support.tables import expect_the_turn_at, failure_note, turn_chair_of

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.e2e

COMMAND_FAILED = text(SOURCE_LANGUAGE, "play.commandFailed")
KREUZ = text(SOURCE_LANGUAGE, "game.kreuz")
SWIPE_HINT = text(SOURCE_LANGUAGE, "play.swipeHint")
TRICK = text(SOURCE_LANGUAGE, "play.trick")
TRICK_POINTS = text(SOURCE_LANGUAGE, "result.trickPoints")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")
CARDS_IN_A_HAND = 10
CARDS_IN_A_TRICK = 3


def lifted_card(person: Page) -> Locator:
    """The card a first tap or key press lifted; while a game is played, only a card of the own hand is pressed."""
    return person.get_by_role("button", pressed=True)


def expect_no_key_takes_a_card_off_turn(person: Page) -> None:
    """Off turn no card plays on a tap: today's surface offers no key, and where a card can be chosen ahead the keys
    only choose it."""
    if look_of(person) is Look.TODAY:
        expect(own_cards(person).locator("button")).to_have_count(0)
    expect(lifted_card(person)).to_have_count(0)


def expect_on_the_felt(table: PlayingTable, laid: list[tuple[int, WireCard]]) -> None:
    """Every viewer sees exactly these cards, each tagged with its player's name.

    A seated viewer's own card is tagged „Du“.
    """
    for person in table.everyone:
        expect(felt_cards(person)).to_have_count(len(laid))
        for seat, card in laid:
            name = YOU if table.pages.get(seat) is person else table.names[seat]
            assert faces_of(felt_cards(person).filter(has=person.get_by_text(name, exact=True))) == {card}


def play_elsewhere_before_the_page_sends(table: PlayingTable, person: Page, card: WireCard) -> None:
    """Another device plays `card` just before the card `person` plays on the page reaches the table."""

    def play_through_the_api_first(route: Route) -> None:
        table.play_through_the_api(card)
        route.continue_()

    person.route(f"**{table.declaring.api_path}{TABLE_CARD_SUFFIX}", play_through_the_api_first)


def expect_the_refusal_with_the_card_still_held(
    table: PlayingTable, seat: int, refused: WireCard, played_elsewhere: WireCard
) -> None:
    """The page tells that its card failed, every viewer sees the card another device played, and the refused card
    is still in the hand."""
    person = table.pages[seat]
    expect(failure_note(person, COMMAND_FAILED)).to_be_visible()
    expect_on_the_felt(table, [(seat, played_elsewhere)])
    expect(own_cards(person)).to_have_count(CARDS_IN_A_HAND - 1)
    assert faces_of(own_cards(person)) >= {refused}


def expect_the_plaque(table: PlayingTable) -> None:
    """Every viewer reads the game's name, and no trick points at a table that does not count them along."""
    for person in table.everyone:
        expect(plaque_of(person).get_by_text(KREUZ, exact=True)).to_be_visible()
        expect(person.get_by_role("group", name=TRICK_POINTS)).to_have_count(0)


def expect_the_turn(table: PlayingTable, seat: int) -> None:
    for person in table.everyone:
        expect(turn_chair_of(person)).to_have_count(1)
        expect_the_turn_at(person, seat)


def lead_after_moving_the_lift(table: PlayingTable, posts: dict[int, list[str]]) -> WireCard:
    """The forehand lifts one card, moves the lift to another and back, and plays with a second tap."""
    forehand_seat = table.seat_at["forehand"]
    forehand = table.pages[forehand_seat]
    expect(own_cards(forehand).locator("button")).to_have_count(CARDS_IN_A_HAND)
    for seat, person in table.pages.items():
        if seat != forehand_seat:
            expect(own_cards(person)).to_have_count(CARDS_IN_A_HAND)
            expect_no_key_takes_a_card_off_turn(person)
            tap(own_cards(person).first)
            tap(own_cards(person).first)
            expect(lifted_card(person)).to_have_count(0)
    lead = table.a_lead_the_middlehand_must_follow()
    other = next(card for card in table.own_cards(forehand_seat) if card != lead)

    tap(card_in_hand(forehand, lead))
    assert faces_of(lifted_card(forehand)) == {lead}
    tap(card_in_hand(forehand, other))
    assert faces_of(lifted_card(forehand)) == {other}
    tap(card_in_hand(forehand, lead))
    expect_on_the_felt(table, [])
    assert all(sent == [] for sent in posts.values())

    tap(card_in_hand(forehand, lead))
    expect_on_the_felt(table, [(forehand_seat, lead)])
    assert len(posts[forehand_seat]) == 1
    return lead


def follow_by_a_double_tap(table: PlayingTable, posts: dict[int, list[str]]) -> WireCard:
    """The middlehand can play only the cards that follow, taps another in vain and double-taps one that follows."""
    middlehand_seat = table.seat_at["middlehand"]
    middlehand = table.pages[middlehand_seat]
    legal = table.legal_cards(middlehand_seat)
    held = set(table.own_cards(middlehand_seat))
    assert set() < legal < held
    expect(own_cards(middlehand).locator("button")).to_have_count(len(legal))
    assert faces_of(own_cards(middlehand).locator("button")) == legal
    assert faces_of(own_cards(middlehand)) == held
    tap(card_in_hand(middlehand, sorted(held - legal)[0]))
    expect(lifted_card(middlehand)).to_have_count(0)
    follow = sorted(legal)[0]
    tap(card_in_hand(middlehand, follow))
    expect(lifted_card(middlehand)).to_have_count(1)
    followed = card_in_hand(middlehand, follow)
    followed.dblclick(position=strip_point(followed))
    return follow


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_trick_is_played_on_the_page_and_every_viewer_sees_it(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    table.leave_the_last_trick_on_the_felt()
    forehand_seat, middlehand_seat = table.seat_at["forehand"], table.seat_at["middlehand"]
    expect_the_plaque(table)
    expect_on_the_felt(table, [])
    posts = {seat: card_posts(person) for seat, person in table.pages.items()}

    lead = lead_after_moving_the_lift(table, posts)
    expect_the_turn(table, middlehand_seat)
    for person in (table.pages[forehand_seat], table.watcher):
        reload_and_wait(person)
    expect_on_the_felt(table, [(forehand_seat, lead)])
    expect_the_turn(table, middlehand_seat)
    expect_the_plaque(table)
    expect_no_key_takes_a_card_off_turn(table.pages[forehand_seat])

    follow = follow_by_a_double_tap(table, posts)
    expect_on_the_felt(table, [(forehand_seat, lead), (middlehand_seat, follow)])
    assert len(posts[middlehand_seat]) == 1

    third = sorted(table.legal_cards(table.seat_at["rearhand"]))[0]
    table.play_through_the_api(third)
    expect_on_the_felt(table, [(forehand_seat, lead), (middlehand_seat, follow), (table.seat_at["rearhand"], third)])
    taker = table.playing()["last_trick"]["taker_seat"]
    expect_the_turn(table, taker)
    expect_the_plaque(table)

    table.play_out(1)
    expect_on_the_felt(table, [(taker, table.led_card())])
    expect(own_cards(table.watcher)).to_have_count(0)
    expect(card_faces_of(table.watcher)).to_have_count(1)
    assert page_errors == []


def test_a_taken_trick_piles_beside_its_taker_for_every_viewer(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    table.leave_the_last_trick_on_the_felt()

    table.play_out(CARDS_IN_A_TRICK + 1)

    taker = table.playing()["last_trick"]["taker_seat"]
    for person in table.everyone:
        expect(pile_of(person)).to_have_count(1)
        expect(pile_tricks_of(person, taker)).to_have_count(1)
    assert page_errors == []


def test_on_the_smallest_phone_every_card_of_the_hand_takes_a_tap_and_two_taps_play_the_first_legal_card(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(SMALL_PHONE)
    forehand_seat = table.seat_at["forehand"]
    forehand = table.pages[forehand_seat]
    expect(own_cards(forehand).locator("button")).to_have_count(CARDS_IN_A_HAND)

    for card in reversed(own_cards(forehand).locator("button").all()):
        card.tap(position=strip_point(card))
        expect(card).to_have_attribute("aria-pressed", "true")
        expect(lifted_card(forehand)).to_have_count(1)
    (first,) = faces_of(lifted_card(forehand))
    lifted = lifted_card(forehand)
    lifted.tap(position=strip_point(lifted))

    expect_on_the_felt(table, [(forehand_seat, first)])
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_stale_page_shows_the_refusal_and_the_stream_corrects_it(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    # The browser logs the refused card as a console error; that refusal is the point of this test.
    table = deal_a_game(form_factor, console=False)
    forehand_seat = table.seat_at["forehand"]
    forehand = table.pages[forehand_seat]
    shown, played_elsewhere = sorted(table.legal_cards(forehand_seat))[:2]
    play_elsewhere_before_the_page_sends(table, forehand, played_elsewhere)

    tap(card_in_hand(forehand, shown))
    tap(card_in_hand(forehand, shown))

    expect_the_refusal_with_the_card_still_held(table, forehand_seat, shown, played_elsewhere)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_keyboard_reaches_only_the_legal_cards_and_plays_with_two_presses(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    forehand_seat, middlehand_seat = table.seat_at["forehand"], table.seat_at["middlehand"]
    lead = table.a_lead_the_middlehand_must_follow()
    table.play_through_the_api(lead)
    middlehand = table.pages[middlehand_seat]
    legal = table.legal_cards(middlehand_seat)
    buttons = own_cards(middlehand).locator("button")
    expect(buttons).to_have_count(len(legal))
    posts = card_posts(middlehand)

    buttons.first.focus()
    for index in range(1, len(legal)):
        middlehand.keyboard.press("Tab")
        expect(buttons.nth(index)).to_be_focused()
    middlehand.keyboard.press("Enter")
    expect(lifted_card(middlehand)).to_have_count(1)
    lifted = faces_of(lifted_card(middlehand))
    assert lifted <= legal
    assert posts == []
    middlehand.keyboard.press("Enter")

    expect_on_the_felt(table, [(forehand_seat, lead), (middlehand_seat, next(iter(lifted)))])
    assert len(posts) == 1
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_after_the_thirtieth_card_no_card_is_left_to_tap_and_nobody_is_on_turn(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    expect_the_plaque(table)
    table.play_out(CARDS_IN_A_GAME - 1)
    last_player = table.pages[table.turn_seat()]
    expect(own_cards(last_player).locator("button")).to_have_count(1)

    tap(own_cards(last_player))
    tap(own_cards(last_player))

    for person in table.everyone:
        expect(own_cards(person)).to_have_count(0)
        expect(turn_chair_of(person)).to_have_count(0)
    assert page_errors == []


POINTERS = [pytest.param(False, id="mouse"), pytest.param(True, id="touch")]
# A move of a fifth of the card's height is far short of playing it, one of its whole height far past.
SHORT_RISE = 0.2
LONG_RISE = 1.0


@pytest.mark.parametrize("touch", POINTERS)
@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_card_moved_upward_past_the_threshold_plays_and_a_short_move_or_a_card_that_may_not_follow_does_not(
    deal_a_game: Callable[..., PlayingTable],
    page_errors: list[str],
    form_factor: dict[str, Any],
    touch: bool,
) -> None:
    table = deal_a_game(form_factor)
    forehand_seat, middlehand_seat = table.seat_at["forehand"], table.seat_at["middlehand"]
    forehand, middlehand = table.pages[forehand_seat], table.pages[middlehand_seat]
    lead = table.a_lead_the_middlehand_must_follow()
    short = next(card for card in sorted(table.own_cards(forehand_seat)) if card != lead)
    posts = card_posts(forehand)

    held = card_in_hand(forehand, short)
    height = height_of(held)
    pointer = Pointer(forehand, touch=touch)
    pointer.press(*strip_of(held))
    pointer.move_by(0, -height * SHORT_RISE)
    pointer.release()
    expect(lifted_card(forehand)).to_have_count(0)
    expect_on_the_felt(table, [])
    assert posts == []

    pointer.press(*strip_of(card_in_hand(forehand, lead)))
    pointer.move_by(0, -height * LONG_RISE)
    pointer.release()
    expect_on_the_felt(table, [(forehand_seat, lead)])
    assert len(posts) == 1

    may_not_follow = sorted(set(table.own_cards(middlehand_seat)) - table.legal_cards(middlehand_seat))[0]
    middle_posts = card_posts(middlehand)
    pointer = Pointer(middlehand, touch=touch)
    pointer.press(*strip_of(card_in_hand(middlehand, may_not_follow)))
    pointer.move_by(0, -height * LONG_RISE)
    pointer.release()
    expect(lifted_card(middlehand)).to_have_count(0)
    expect(own_cards(middlehand)).to_have_count(CARDS_IN_A_HAND)
    assert middle_posts == []
    assert page_errors == []


def test_a_key_pressed_on_a_card_after_a_touch_drag_that_did_not_play_acts_at_once(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    forehand = table.pages[table.seat_at["forehand"]]
    held = card_in_hand(forehand, sorted(table.legal_cards(table.seat_at["forehand"]))[0])
    pointer = Pointer(forehand, touch=True)
    pointer.press(*strip_of(held))
    pointer.move_by(0, -height_of(held) * SHORT_RISE)
    pointer.release()

    held.locator("button").focus()
    forehand.keyboard.press("Enter")

    expect(lifted_card(forehand)).to_have_count(1)
    assert page_errors == []


def test_a_move_the_system_cancels_plays_no_card(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    forehand = table.pages[table.seat_at["forehand"]]
    posts = card_posts(forehand)
    held = card_in_hand(forehand, table.a_lead_the_middlehand_must_follow())
    pointer = Pointer(forehand, touch=True)
    pointer.press(*strip_of(held))
    pointer.move_by(0, -height_of(held) * LONG_RISE)

    pointer.cancel()

    expect(lifted_card(forehand)).to_have_count(0)
    expect_on_the_felt(table, [])
    assert posts == []
    assert page_errors == []


def test_a_card_moved_with_the_secondary_mouse_button_is_not_played(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(DESKTOP)
    forehand = table.pages[table.seat_at["forehand"]]
    held = card_in_hand(forehand, table.a_lead_the_middlehand_must_follow())
    posts = card_posts(forehand)
    pointer = Pointer(forehand, touch=False)
    pointer.press(*strip_of(held), button="right")
    pointer.move_by(0, -height_of(held) * LONG_RISE)

    pointer.release()

    expect(lifted_card(forehand)).to_have_count(0)
    expect_on_the_felt(table, [])
    assert posts == []
    assert page_errors == []


def test_a_second_finger_moved_far_while_a_first_drags_a_card_plays_no_card(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    forehand_seat = table.seat_at["forehand"]
    forehand = table.pages[forehand_seat]
    dragged, other = sorted(table.legal_cards(forehand_seat))[:2]
    held, touched = card_in_hand(forehand, dragged), card_in_hand(forehand, other)
    posts = card_posts(forehand)
    pointer = Pointer(forehand, touch=True)
    pointer.press(*strip_of(held))
    pointer.move_by(0, -height_of(held) * SHORT_RISE)
    pointer.press_second_finger(*strip_of(touched))
    pointer.move_second_finger_by(-height_of(touched) * LONG_RISE)

    pointer.lift_second_finger()

    expect(lifted_card(forehand)).to_have_count(0)
    assert posts == []
    pointer.release()
    expect_on_the_felt(table, [])
    assert posts == []
    assert page_errors == []


@pytest.mark.parametrize("touch", POINTERS)
def test_a_card_dropped_past_the_threshold_whose_play_is_refused_shows_the_note_and_stays_in_the_hand(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], *, touch: bool
) -> None:
    # The browser logs the refused card as a console error; that refusal is the point of this test.
    table = deal_a_game(PHONE if touch else DESKTOP, console=False)
    forehand_seat = table.seat_at["forehand"]
    forehand = table.pages[forehand_seat]
    shown, played_elsewhere = sorted(table.legal_cards(forehand_seat))[:2]
    play_elsewhere_before_the_page_sends(table, forehand, played_elsewhere)
    held = card_in_hand(forehand, shown)
    pointer = Pointer(forehand, touch=touch)
    pointer.press(*strip_of(held))
    pointer.move_by(0, -height_of(held) * LONG_RISE)

    pointer.release()

    expect_the_refusal_with_the_card_still_held(table, forehand_seat, shown, played_elsewhere)
    assert page_errors == []


def test_a_mouse_pressed_outside_the_hand_and_let_go_over_a_card_neither_plays_nor_lifts_it(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(DESKTOP)
    forehand = table.pages[table.seat_at["forehand"]]
    posts = card_posts(forehand)
    pointer = Pointer(forehand, touch=False)
    pointer.press(0, 0)
    pointer.move_by(*strip_of(card_in_hand(forehand, table.a_lead_the_middlehand_must_follow())))

    pointer.release()

    expect(lifted_card(forehand)).to_have_count(0)
    expect_on_the_felt(table, [])
    assert posts == []
    assert page_errors == []


def test_the_lifted_card_shows_the_hint_that_a_second_tap_or_a_swipe_up_plays_it(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(DESKTOP)
    forehand = table.pages[table.seat_at["forehand"]]
    hint = forehand.get_by_role("img", name=SWIPE_HINT)
    expect(hint).to_have_count(0)

    tap(own_cards(forehand).locator("button").first)

    expect(hint).to_be_visible()
    assert page_errors == []
