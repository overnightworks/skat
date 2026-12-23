"""The new look „Unter der Lampe“ on a phone held sideways and on a tablet held either way: a hand is bid, declared
and played with the own chair, the hand and the key the table waits on in view at each step,
and a game's sheet reads at 390 pixels.

On the screens held upright the own name reads whole and no part of the own chair covers another, the keys of the
near row cover no part of the chair or of each other, and the play row, the bid panel and the declarer's tray cover no
part of the chair, with the Anruf key, without it and in a call's frame.

The module runs on `lampe` alone, which draws these layouts.
"""

from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import pytest
from playwright.sync_api import Page, expect

from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import STEP_KEY, dealt_table, pass_key
from tests.e2e.support.boxes import covered_by
from tests.e2e.support.browser_coverage import served_from
from tests.e2e.support.call_frame import (
    CALL_ORIGIN,
    FRAME,
    HOPIN_FRAME_SIZES,
    frame_of_size,
    page_holding,
    serve_on_the_frame_site,
    table_url,
)
from tests.e2e.support.declaring import ANNOUNCE, button_of, hand_key
from tests.e2e.support.hands import (
    card_in_hand,
    cards_to_play_now,
    deal_playing_table,
    pile_tricks_of,
    playable_cards,
    tap,
)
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
    from collections.abc import Callable, Collection, Iterator

    from playwright.sync_api import Frame, FrameLocator, Locator

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer
    from tests.e2e.support.sessions import SignedInMember

pytestmark = pytest.mark.e2e

KREUZ = text(SOURCE_LANGUAGE, "game.kreuz")
CALL = text(SOURCE_LANGUAGE, "table.call")
NEAR_CHAIR = '.chair[data-place="near"]'
# The chair's box and whatever grows out of it.
OWN_CHAIR = (NEAR_CHAIR, f"{NEAR_CHAIR} *")
# What stands above the own chair: the line and keys of a turn in play, the bid panel and the declarer's tray.
PLAY_ROW = ".play-row"
BID_PANEL = ".bid"
DECLARERS_TRAY = ".declare"
CARDS_IN_A_TRICK = 3
# Eight of a game's ten tricks and the lead of the ninth, which the seat on turn has to follow.
CARDS_INTO_THE_NINTH_TRICK = CARDS_IN_A_GAME - 2 * CARDS_IN_A_TRICK + 1
KEYS_OF_THE_NEAR_ROW = (".call-key", ".tray-key", ".last-key")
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


def expect_the_own_chair_to_read(scope: Page | Frame, keys: tuple[str, ...]) -> None:
    """The own name is whole, no part of the own chair lies on the taken tricks, and no key covers the chair."""
    name = f"{NEAR_CHAIR} .name"
    assert scope.locator(name).evaluate("name => name.scrollWidth <= name.clientWidth"), "the own name is cut"
    pile = f"{NEAR_CHAIR} .pile"
    if scope.locator(pile).count():
        assert covered_by(scope, f"{pile} *", (name, f"{NEAR_CHAIR} .tag", f"{NEAR_CHAIR} .coaster")) == []
    for position, key in enumerate(keys):
        assert covered_by(scope, key, (*OWN_CHAIR, *keys[position + 1 :])) == []


def expect_the_panel_to_leave_the_own_chair(
    table: PlayingTable, scope: Page | Frame, hand: Page | FrameLocator, seat: int, panel: str
) -> None:
    """`panel` stands on `seat`'s page and covers no part of its own chair; `hand` is where that page's cards are read.

    Off turn the play row holds a line only for a card chosen ahead, so one is chosen, and taken back before it falls.
    """
    chosen = None
    if panel == PLAY_ROW and seat != table.turn_seat():
        chosen = card_in_hand(hand, sorted(table.own_cards(seat))[0])
        tap(chosen)
    expect(scope.locator(panel)).to_be_visible()
    assert covered_by(scope, panel, OWN_CHAIR) == []
    if chosen is not None:
        tap(chosen)
        expect(scope.locator(panel)).to_have_count(0)


class Step(NamedTuple):
    """Where the two games stand: the tricks on the piles, and the panel above the chair on the named seats' pages."""

    table: PlayingTable
    tricks: int
    panel: str | None
    seats: Collection[int]


def shown_on_every_page(
    table: PlayingTable, tricks: int, panel: str | None = None, seats: Collection[int] | None = None
) -> Step:
    for person in table.pages.values():
        expect(pile_tricks_of(person)).to_have_count(tricks)
    return Step(table, tricks, panel, table.pages.keys() if seats is None else seats)


def play_into_the_second_game_in_steps(table: PlayingTable) -> Iterator[Step]:
    """The first game up to its ninth trick and its result, then the second game's auction, its declarer's tray and its
    play up to the ninth trick. In the second game the total's coaster lies on the chair; the declarer takes what he
    can, so his pile grows long.
    """
    played = table.play_until_the_declarer_takes_a_trick(at_most=CARDS_INTO_THE_NINTH_TRICK)
    yield shown_on_every_page(table, played // CARDS_IN_A_TRICK, PLAY_ROW)
    table.play_until_the_declarer_takes_a_trick()
    yield shown_on_every_page(table, 0)
    table.start_the_next_hand()
    yield shown_on_every_page(table, 0, BID_PANEL)
    table.declaring.bid_the_next_hand()
    yield shown_on_every_page(table, 0, DECLARERS_TRAY, (table.declaring.declarer_seat,))
    second = table.declare_the_next_game()
    played = second.play_until_the_declarer_takes_a_trick(at_most=CARDS_INTO_THE_NINTH_TRICK)
    yield shown_on_every_page(second, played // CARDS_IN_A_TRICK, PLAY_ROW)


@pytest.mark.parametrize("call_app", [True, False], ids=["with-the-anruf-key", "without-a-call-origin"])
@pytest.mark.parametrize("form_factor", UPRIGHT_SCREENS)
def test_the_own_chair_reads_whole_beside_the_keys_of_the_near_row_into_the_second_game(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    e2e_server: RunningServer,
    framing_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    call_app: bool,
) -> None:
    server = framing_server if call_app else e2e_server
    table = deal_playing_table(
        open_person, server, member_of, page_errors, {**form_factor, "server": server}, console=False
    )

    for step in play_into_the_second_game_in_steps(table):
        for seat, seated in step.table.pages.items():
            expect(seated.get_by_role("link", name=CALL)).to_have_count(int(call_app))
            if step.panel is not None and seat in step.seats:
                expect_the_panel_to_leave_the_own_chair(step.table, seated, seated, seat, step.panel)
            expect_the_own_chair_to_read(seated, KEYS_OF_THE_NEAR_ROW if call_app else KEYS_OF_THE_NEAR_ROW[1:])


def test_the_own_chair_reads_whole_in_a_calls_frame_into_the_second_game(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
) -> None:
    table = deal_playing_table(
        open_person, framing_server, member_of, page_errors, {**PHONE, "server": framing_server}, console=False
    )
    address = table_url(framing_server, f"{TABLE_PAGE_PREFIX}{table.declaring.table_id}")
    held = page_holding(address, frame_of_size(*HOPIN_FRAME_SIZES["374x564"]))

    for step in play_into_the_second_game_in_steps(table):
        for seat, seated in step.table.pages.items():
            framed = seated.context.new_page()
            with served_from(CALL_ORIGIN, framed, browser_coverage, held):
                framed.goto(f"{CALL_ORIGIN}/")
                call = framed.frame_locator(FRAME)
                expect(pile_tricks_of(call)).to_have_count(step.tricks)
                frame = framed.locator(FRAME).element_handle().content_frame()
                assert frame is not None
                if step.panel is not None and seat in step.seats:
                    expect_the_panel_to_leave_the_own_chair(step.table, frame, call, seat, step.panel)
                expect_the_own_chair_to_read(frame, KEYS_OF_THE_NEAR_ROW[1:])
            framed.close()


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
