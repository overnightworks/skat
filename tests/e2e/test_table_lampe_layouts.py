"""The new look „Unter der Lampe“ on a phone held sideways and on a tablet held either way: a hand is bid, declared
and played with the own chair, the hand and the key the table waits on in view at each step, the menu scrolls inside
itself on a screen only 260 pixels high, and a game's sheet reads at 390 pixels.

The module runs on `lampe` alone, which draws these layouts.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import STEP_KEY, dealt_table, pass_key
from tests.e2e.support.declaring import ANNOUNCE, button_of, hand_key
from tests.e2e.support.hands import cards_to_play_now, deal_playing_table, playable_cards, tap
from tests.e2e.support.lampe import (
    expect_the_own_chair_the_hand_and_the_waited_key_in_the_viewport,
    menu_key,
    table_menu,
)
from tests.e2e.support.people import LOW_PHONE, PHONE, PHONE_SIDEWAYS, TABLET_SIDEWAYS, TABLET_UPRIGHT
from tests.e2e.support.series import open_the_game
from tests.support.played_game import CARDS_IN_A_GAME

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.e2e.support.sessions import SignedInMember

pytestmark = pytest.mark.e2e

KREUZ = text(SOURCE_LANGUAGE, "game.kreuz")
CARDS_IN_A_TRICK = 3
SIZES = [
    pytest.param(PHONE_SIDEWAYS, id="844x390"),
    pytest.param(TABLET_UPRIGHT, id="768x1024"),
    pytest.param(TABLET_SIDEWAYS, id="1024x768"),
]


def seen(person: Page, waited_key: Callable[[Page], Any], shot: Path) -> None:
    """The own chair, the hand and the waited key are in the viewport, and the screen is kept as it shows."""
    expect_the_own_chair_the_hand_and_the_waited_key_in_the_viewport(person, waited_key(person))
    person.screenshot(path=shot)


@pytest.mark.parametrize("form_factor", SIZES)
def test_a_hand_is_bid_declared_and_played_with_the_own_chair_the_hand_and_the_waited_key_in_view(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    output_path: str,
    form_factor: dict[str, Any],
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    shots = Path(output_path)
    bid_key = lambda person: person.locator(STEP_KEY)  # noqa: E731
    for turn, (person, waited_key) in enumerate(
        (
            (table.middlehand, bid_key),
            (table.forehand, pass_key),
            (table.middlehand, bid_key),
            (table.rearhand, pass_key),
        )
    ):
        seen(person, waited_key, shots / f"bidding-{turn}.png")
        waited_key(person).click()

    declarer = table.middlehand
    seen(declarer, hand_key, shots / "declaring-choice.png")
    hand_key(declarer).click()
    button_of(declarer, KREUZ).click()
    seen(declarer, lambda person: button_of(person, ANNOUNCE), shots / "declaring-game.png")
    button_of(declarer, ANNOUNCE).click()

    for turn, person in enumerate((table.forehand, table.middlehand, table.rearhand)):
        expect(cards_to_play_now(person).first).to_be_visible()
        seen(person, lambda page: playable_cards(page).first, shots / f"playing-{turn}.png")
        tap(playable_cards(person).first)
        tap(playable_cards(person).first)
    assert page_errors == []


def test_the_menu_scrolls_inside_itself_on_a_screen_260_pixels_high(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    output_path: str,
) -> None:
    person = dealt_table(open_person, e2e_server, page_errors, LOW_PHONE).middlehand

    menu_key(person).click()

    menu = table_menu(person)
    expect(menu).to_be_in_viewport(ratio=1)
    assert menu.evaluate("panel => panel.scrollHeight > panel.clientHeight")
    last_row = menu.get_by_role("button").last
    last_row.scroll_into_view_if_needed()
    expect(last_row).to_be_in_viewport(ratio=1)
    person.screenshot(path=Path(output_path) / "menu.png")
    assert page_errors == []


def test_a_games_sheet_reads_at_390_pixels(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    output_path: str,
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE)
    table.play_out(CARDS_IN_A_GAME)
    person = table.pages[table.declarer_seat]

    sheet = open_the_game(person)

    expect(sheet).to_be_in_viewport()
    person.screenshot(path=Path(output_path) / "game-sheet.png")
    assert page_errors == []
