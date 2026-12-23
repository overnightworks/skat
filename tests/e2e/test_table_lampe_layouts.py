"""The new look „Unter der Lampe“ on a phone held sideways and on a tablet held either way: a hand is bid, declared
and played with the own chair, the hand and the key the table waits on in view at each step,
and a game's sheet reads at 390 pixels.

The keys of the near row cover no part of the own chair or of each other on the screens held upright.

The module runs on `lampe` alone, which draws these layouts.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import STEP_KEY, dealt_table, pass_key
from tests.e2e.support.boxes import covered_by
from tests.e2e.support.call_frame import CALL_ORIGIN, serve_on_the_frame_site
from tests.e2e.support.declaring import ANNOUNCE, button_of, hand_key
from tests.e2e.support.hands import cards_to_play_now, deal_playing_table, playable_cards, tap
from tests.e2e.support.lampe import (
    OUTERMOST_CARD_IN_VIEW,
    expect_the_own_chair_the_hand_and_the_waited_key_in_the_viewport,
    result_card,
    result_course,
    wood,
)
from tests.e2e.support.people import DESKTOP, PHONE, PHONE_SIDEWAYS, SMALL_PHONE, TABLET_SIDEWAYS, TABLET_UPRIGHT
from tests.e2e.support.series import open_the_game
from tests.support.played_game import CARDS_IN_A_GAME

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from playwright.sync_api import Locator

    from tests.e2e.support.server import RunningServer
    from tests.e2e.support.sessions import SignedInMember

pytestmark = pytest.mark.e2e

KREUZ = text(SOURCE_LANGUAGE, "game.kreuz")
CALL = text(SOURCE_LANGUAGE, "table.call")
NEAR_CHAIR = '.chair[data-place="near"]'
# The chair's box and whatever grows out of it.
OWN_CHAIR = (NEAR_CHAIR, f"{NEAR_CHAIR} *")
CARDS_IN_A_TRICK = 3
TALL_UPRIGHT = {"viewport": {"width": 1200, "height": 1920}}
# The browser lays boxes out at fractions of a pixel.
HALF_A_PIXEL = 0.5
SIZES = [
    pytest.param(PHONE_SIDEWAYS, id="844x390"),
    pytest.param(TABLET_UPRIGHT, id="768x1024"),
    pytest.param(TABLET_SIDEWAYS, id="1024x768"),
]


UPRIGHT_SCREENS = [
    pytest.param(SMALL_PHONE, id="360x740"),
    pytest.param({**PHONE, "viewport": {"width": 375, "height": 667}}, id="375x667"),
    pytest.param(PHONE, id="390x844"),
    pytest.param(TABLET_UPRIGHT, id="768x1024"),
]


@pytest.fixture(scope="module")
def framing_server(e2e_server: RunningServer, tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """A server with the call app's origin set, where a seated person has the Anruf key."""
    yield from serve_on_the_frame_site(e2e_server, tmp_path_factory.mktemp("near-row"), call_origin=CALL_ORIGIN)


def step_key(person: Page) -> Locator:
    return person.locator(STEP_KEY)


def seen(person: Page, waited_key: Callable[[Page], Any], shot: Path, *, waited_key_in_view: float = 1) -> None:
    """The own chair, the hand and the waited key are in the viewport, and the screen is kept as it shows."""
    expect_the_own_chair_the_hand_and_the_waited_key_in_the_viewport(
        person, waited_key(person), waited_key_in_view=waited_key_in_view
    )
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
    for turn, (person, waited_key) in enumerate(
        (
            (table.middlehand, step_key),
            (table.forehand, pass_key),
            (table.rearhand, pass_key),
        )
    ):
        expect(waited_key(person)).to_be_enabled()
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
        seen(
            person,
            lambda page: playable_cards(page).first,
            shots / f"playing-{turn}.png",
            waited_key_in_view=OUTERMOST_CARD_IN_VIEW,
        )
        tap(playable_cards(person).first)
        tap(playable_cards(person).first)
    assert page_errors == []


@pytest.mark.parametrize(
    "form_factor",
    [
        pytest.param(PHONE, id="390x844"),
        pytest.param(DESKTOP, id="1280x800"),
        pytest.param(TALL_UPRIGHT, id="1200x1920"),
    ],
)
def test_the_tilted_table_stays_inside_the_backdrop_a_call_clips(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)

    wood_below_the_backdrop = wood(table.forehand).evaluate(
        """rim => rim.getBoundingClientRect().bottom
            - rim.closest(".plane-wrap").getBoundingClientRect().bottom"""
    )

    assert wood_below_the_backdrop <= HALF_A_PIXEL
    assert page_errors == []


@pytest.mark.parametrize("form_factor", UPRIGHT_SCREENS)
def test_the_keys_of_the_near_row_cover_no_part_of_the_own_chair_after_a_trick_and_after_the_result(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(
        open_person,
        framing_server,
        member_of,
        page_errors,
        {**form_factor, "server": framing_server},
        console=False,
    )
    seated = table.pages[table.declarer_seat]
    for cards in (CARDS_IN_A_TRICK, CARDS_IN_A_GAME - CARDS_IN_A_TRICK):
        table.play_out(cards)
        expect(seated.get_by_role("link", name=CALL)).to_be_visible()
        assert covered_by(seated, ".call-key", (*OWN_CHAIR, ".tray-key", ".last-key")) == []
        assert covered_by(seated, ".tray-key", (*OWN_CHAIR, ".last-key")) == []
        assert covered_by(seated, ".last-key", OWN_CHAIR) == []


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


def test_a_result_on_a_tablet_held_sideways_reads_its_course_whole(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    output_path: str,
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, TABLET_SIDEWAYS)
    table.play_out(CARDS_IN_A_GAME)
    person = table.pages[table.declarer_seat]

    expect(result_course(person)).to_be_visible()

    card = result_card(person).bounding_box()
    course = result_course(person).bounding_box()
    assert card is not None
    assert course is not None
    assert course["x"] + course["width"] <= card["x"] + card["width"]
    person.screenshot(path=Path(output_path) / "result.png")
    assert page_errors == []
