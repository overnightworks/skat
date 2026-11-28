import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, ClassVar
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.audio import VOICES_OF_ONE_CARD, tap, voices_started
from tests.e2e.support.browser import hide_the_tab, record_page_errors
from tests.e2e.support.declaring import AuctionCall, DeclaringTable, bids, holds, passes, reload_and_wait
from tests.e2e.support.hands import TURN_CHAIR, PlayingTable, deal_playing_table
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.result_card import CARD as RESULT_CARD
from tests.e2e.support.server import AlwaysTheSameDeal, skat_on_new_database
from tests.e2e.support.tables import chair_of, watch
from tests.e2e.support.turn_key import SETTINGS_KEY, let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

TRICK = text(SOURCE_LANGUAGE, "play.trick")
LAST_TRICK = text(SOURCE_LANGUAGE, "play.lastTrick")
DECIDING_TRICK = text(SOURCE_LANGUAGE, "result.decidingTrick")
WEITER = text(SOURCE_LANGUAGE, "table.weiter")
PILE = ".pile"
# The room names its motion set while one is in force.
MOVING_ROOM = ".room[data-motion]"
PLAYABLE_CARD = ".own-hand .card button"
CARD_FACE = ".card-face"
CARDS_IN_A_TRICK = 3
# The page owns how long a trick rests and glides; the clock is stepped this far at a time until a state shows.
CLOCK_STEP_MILLISECONDS = 50
# Further than any set rests and glides together, so a trick still on the felt after it is meant to lie there.
FAR_PAST_ANY_SWEEP_MILLISECONDS = 5000
# A sweep sounds as one noise burst and one tone in the set „Stammtisch“.
VOICES_OF_ONE_SWEEP = 2
# The thirtieth card ends the hand.
CARDS_IN_A_HAND = 30
# In this deal the forehand's Null, his strongest card on each trick against the opponents' weakest, falls in trick 3.
DEAL_WHERE_THE_FOREHANDS_NULL_FALLS_IN_THE_THIRD_TRICK = 12
CARDS_UNTIL_THE_DECIDING_TRICK_ENDS = 3 * CARDS_IN_A_TRICK
# An installed clock keeps ticking until paused, and pausing only moves time forward, so it stops this far ahead.
CLOCK_HOLD_LEAD = timedelta(seconds=5)


class DeclarerLeadsTable(DeclaringTable):
    """The forehand outbids the middlehand, so the declarer leads the first trick."""

    declarer_position = "forehand"
    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        holds("forehand"),
        passes("middlehand"),
        passes("rearhand"),
    )


@pytest.fixture(scope="module")
def e2e_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """This module's Skat, which deals every hand alike, so a Null lost early falls in the same trick each run."""
    random_source = AlwaysTheSameDeal(DEAL_WHERE_THE_FOREHANDS_NULL_FALLS_IN_THE_THIRD_TRICK)
    with skat_on_new_database(tmp_path_factory, random_source=random_source) as server:
        yield server


@pytest.fixture
def null_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> PlayingTable:
    """A Null the declarer leads; he plays his strongest cards, so his first trick, the third, decides it early."""
    return deal_playing_table(
        open_person, e2e_server, member_of, page_errors, form_factor, game="null", declaring=DeclarerLeadsTable
    )


@pytest.fixture
def table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> PlayingTable:
    return deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)


@pytest.fixture
def won_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> PlayingTable:
    """A Kreuz the forehand declares at the lowest bid; he wins it when every seat plays its first legal card."""
    return deal_playing_table(
        open_person, e2e_server, member_of, page_errors, form_factor, declaring=DeclarerLeadsTable
    )


def hold_the_clock(page: Page) -> None:
    """The page's clock stands from here on, so only the test moves it."""
    page.clock.install()
    page.clock.pause_at(datetime.now(UTC) + CLOCK_HOLD_LEAD)


def open_watcher(
    open_person: Callable[..., Page],
    page_errors: list[str],
    table: PlayingTable,
    form_factor: dict[str, Any],
    *,
    stored: dict[str, Any] | None = None,
    moving: bool = True,
    clock: bool = True,
) -> Page:
    """The table's watcher page, moving unless the device asks for less, with a clock only the test moves."""
    watcher = record_page_errors(
        open_person(reduced_motion="no-preference" if moving else "reduce", **form_factor), page_errors
    )
    if stored is not None:
        watcher.add_init_script(f"localStorage.setItem({SETTINGS_KEY!r}, {json.dumps(json.dumps(stored))})")
    if clock:
        hold_the_clock(watcher)
    watch(watcher, table.declaring.server, urlsplit(table.watcher.url).path)
    # The first key press wakes the sound.
    tap(watcher)
    return watcher


def felt_cards(page: Page) -> Locator:
    return page.get_by_role("list", name=TRICK, exact=True).get_by_role("listitem")


def last_trick_pile(page: Page) -> Locator:
    """The pile that holds the last trick, which a tap shows again."""
    return page.get_by_role("button", name=LAST_TRICK, exact=True)


def run_until(page: Page, shown: Locator, count: int) -> int:
    """Steps the held clock until `shown` finds `count` elements, and returns the milliseconds that took."""
    elapsed = 0
    while shown.count() != count:
        assert elapsed < FAR_PAST_ANY_SWEEP_MILLISECONDS, f"{shown} never found {count} elements"
        page.clock.run_for(CLOCK_STEP_MILLISECONDS)
        elapsed += CLOCK_STEP_MILLISECONDS
    return elapsed


def rest_until_piled(page: Page) -> int:
    """Runs a finished trick through its rest and its sweep; the milliseconds until it has left the felt."""
    return run_until(page, felt_cards(page), 0)


def taker_of_the_last_trick(table: PlayingTable) -> int:
    return table.playing()["last_trick"]["taker_seat"]


def expect_the_piles(page: Page, table: PlayingTable) -> None:
    """Every seat's pile holds one back for each trick it has taken, and no seat that took none has a pile."""
    for taken in table.playing()["taken"]:
        pile = page.locator(f"{PILE}[data-seat='{taken['seat']}']")
        expect(pile).to_have_count(1 if taken["tricks"] else 0)
        if taken["tricks"]:
            expect(pile.locator(".card")).to_have_count(taken["tricks"])


def expect_the_last_trick_on(page: Page, seat: int) -> None:
    """One pile alone shows the last trick again at a tap, and it lies at the chair of `seat`."""
    expect(last_trick_pile(page)).to_have_count(1)
    expect(chair_of(page, seat).get_by_role("button", name=LAST_TRICK, exact=True)).to_have_count(1)


def expect_nobody_on_turn(page: Page) -> None:
    expect(page.locator(TURN_CHAIR)).to_have_count(0)


def expect_the_turn_at(page: Page, seat: int) -> None:
    expect(page.locator(TURN_CHAIR)).to_have_attribute("data-seat", str(seat))


def expect_the_result_only_after_the_last_trick_rested(watcher: Page) -> None:
    """The hand's last trick lies on the felt with no result yet, and the result shows once the trick has left it."""
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)
    expect(watcher.locator(RESULT_CARD)).to_have_count(0)
    assert run_until(watcher, watcher.locator(RESULT_CARD), 1) > 0
    expect(felt_cards(watcher)).to_have_count(0)


def expect_the_deciding_trick_as_a_row_on_the_result(watcher: Page) -> None:
    expect(watcher.locator(RESULT_CARD)).to_have_count(1)
    deciding = watcher.locator(RESULT_CARD).get_by_role("list", name=DECIDING_TRICK)
    expect(deciding.get_by_role("listitem")).to_have_count(CARDS_IN_A_TRICK)
    expect(felt_cards(watcher)).to_have_count(0)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_finished_trick_rests_then_lies_on_its_winners_pile_with_one_sweep_sound(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor)
    table.play_out(CARDS_IN_A_TRICK)

    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)
    first_taker = taker_of_the_last_trick(table)
    expect_nobody_on_turn(watcher)
    expect(watcher.locator(PILE)).to_have_count(0)
    sounded_before = len(voices_started(watcher))

    assert rest_until_piled(watcher) > 0

    assert len(voices_started(watcher)) == sounded_before + VOICES_OF_ONE_SWEEP
    expect_the_piles(watcher, table)
    expect_the_last_trick_on(watcher, first_taker)
    expect_the_turn_at(watcher, table.turn_seat())

    sounded_after_first_sweep = len(voices_started(watcher))
    table.play_out(CARDS_IN_A_TRICK)

    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)
    expect_nobody_on_turn(watcher)
    expect_the_last_trick_on(watcher, first_taker)
    second_taker = taker_of_the_last_trick(table)
    rest_until_piled(watcher)
    expect_the_piles(watcher, table)
    expect_the_last_trick_on(watcher, second_taker)
    second_trick = CARDS_IN_A_TRICK * VOICES_OF_ONE_CARD + VOICES_OF_ONE_SWEEP
    assert len(voices_started(watcher)) == sounded_after_first_sweep + second_trick
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_result_waits_for_the_last_trick_to_rest_and_sweep_to_its_winner(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor)

    table.play_out(CARDS_IN_A_HAND)

    expect_the_result_only_after_the_last_trick_rested(watcher)
    assert table.result()["ordinal"] > 0
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_won_hand_shows_its_result_only_after_its_last_trick_has_rested(
    won_table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, won_table, form_factor)

    won_table.play_out(CARDS_IN_A_HAND)

    expect_the_result_only_after_the_last_trick_rested(watcher)
    assert won_table.result()["won"] is True
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_result_shows_at_once_with_reduced_motion(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor, moving=False)
    table.play_out(CARDS_IN_A_HAND)

    expect(watcher.locator(RESULT_CARD)).to_have_count(1)
    expect(felt_cards(watcher)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_reload_shows_the_result_directly(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table.play_out(CARDS_IN_A_HAND)

    watcher = open_watcher(open_person, page_errors, table, form_factor)

    expect(watcher.locator(RESULT_CARD)).to_have_count(1)
    expect(felt_cards(watcher)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize("motion_set", ["verspielt", "dezent"])
def test_the_weiter_key_shows_when_the_result_rises_for_a_seated_player_whose_page_moves(
    table: PlayingTable, page_errors: list[str], motion_set: str
) -> None:
    player = table.pages[table.declarer_seat]
    hold_the_clock(player)
    let_it_move(player, motion_set)
    table.play_out(CARDS_IN_A_HAND)

    run_until(player, player.locator(RESULT_CARD), 1)

    expect(player.get_by_role("button", name=WEITER, exact=True)).to_be_visible()
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_quiet_set_piles_a_finished_trick_sooner_than_the_playful_set(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    quiet = open_watcher(open_person, page_errors, table, form_factor, stored={"motionSet": "dezent"})
    playful = open_watcher(open_person, page_errors, table, form_factor)
    table.play_out(CARDS_IN_A_TRICK)
    expect(felt_cards(quiet)).to_have_count(CARDS_IN_A_TRICK)
    expect(felt_cards(playful)).to_have_count(CARDS_IN_A_TRICK)

    quiet_milliseconds = rest_until_piled(quiet)

    expect_the_piles(quiet, table)
    assert quiet_milliseconds < rest_until_piled(playful)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_tap_on_the_winners_pile_shows_the_last_trick_and_any_tap_or_the_next_card_closes_it(
    table: PlayingTable, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table.play_out(CARDS_IN_A_TRICK)
    taker = taker_of_the_last_trick(table)
    last = table.playing()["last_trick"]
    seated = table.pages[taker]
    expect_the_piles(seated, table)
    expect_the_last_trick_on(seated, taker)
    posts: list[str] = []
    seated.on("request", lambda request: posts.append(request.url) if request.method == "POST" else None)

    last_trick_pile(seated).click()

    shown = seated.get_by_role("dialog", name=LAST_TRICK, exact=True)
    expect(shown).to_have_count(1)
    faces = shown.locator(CARD_FACE)
    expect(faces).to_have_count(CARDS_IN_A_TRICK)
    drawn = faces.evaluate_all("faces => faces.map(face => [face.dataset.suit, face.dataset.rank])")
    assert [tuple(card) for card in drawn] == [(card["suit"], card["rank"]) for card in last["cards"]]

    seated.locator(PLAYABLE_CARD).first.click()

    expect(shown).to_have_count(0)
    expect(seated.get_by_role("button", pressed=True)).to_have_count(0)
    assert posts == []

    last_trick_pile(seated).click()
    expect(shown).to_have_count(1)
    seated.keyboard.press("Escape")
    expect(shown).to_have_count(0)

    last_trick_pile(seated).click()
    expect(shown).to_have_count(1)
    table.play_out(1)
    expect(shown).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_with_liegen_lassen_the_trick_lies_until_the_next_lead_also_after_a_reload_and_no_pile_shows_it_meanwhile(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor, stored={"lastTrick": "stay"})
    table.play_out(CARDS_IN_A_TRICK)

    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)
    expect(last_trick_pile(watcher)).to_have_count(0)
    expect(watcher.locator(PILE)).to_have_count(0)
    watcher.clock.run_for(FAR_PAST_ANY_SWEEP_MILLISECONDS)
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)

    reload_and_wait(watcher)
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)
    expect(last_trick_pile(watcher)).to_have_count(0)

    table.play_out(1)

    expect(felt_cards(watcher)).to_have_count(1)
    expect_the_piles(watcher, table)
    expect_the_last_trick_on(watcher, taker_of_the_last_trick(table))
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_with_reduced_motion_the_trick_is_piled_at_once_and_still_sounds(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor, moving=False)
    table.play_out(CARDS_IN_A_TRICK - 1)
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK - 1)
    sounded_before = len(voices_started(watcher))

    table.play_out(1)

    expect(felt_cards(watcher)).to_have_count(0)
    expect_the_piles(watcher, table)
    expect_the_last_trick_on(watcher, taker_of_the_last_trick(table))
    expect_the_turn_at(watcher, table.turn_seat())
    assert len(voices_started(watcher)) == sounded_before + VOICES_OF_ONE_CARD + VOICES_OF_ONE_SWEEP
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_device_that_asks_for_reduced_motion_while_a_trick_lies_sees_it_piled(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor)
    table.play_out(CARDS_IN_A_TRICK)
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)

    watcher.emulate_media(reduced_motion="reduce")
    expect(watcher.locator(MOVING_ROOM)).to_have_count(0)
    rest_until_piled(watcher)

    expect_the_piles(watcher, table)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_reload_and_a_window_that_turns_hidden_show_the_trick_piled(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor)
    table.play_out(CARDS_IN_A_TRICK)
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)

    hide_the_tab(watcher, hidden=True)

    expect(felt_cards(watcher)).to_have_count(0)
    expect_the_piles(watcher, table)

    reload_and_wait(watcher)
    expect(felt_cards(watcher)).to_have_count(0)
    expect_the_piles(watcher, table)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_muted_page_sweeps_without_a_sound(
    table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, table, form_factor, stored={"muted": True})
    table.play_out(CARDS_IN_A_TRICK)
    expect(felt_cards(watcher)).to_have_count(CARDS_IN_A_TRICK)

    rest_until_piled(watcher)

    expect_the_piles(watcher, table)
    assert voices_started(watcher) == []
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize("motion_set", ["verspielt", "dezent"])
def test_a_null_lost_early_shows_its_result_only_after_its_deciding_trick_has_rested(
    null_table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
    motion_set: str,
) -> None:
    watcher = open_watcher(open_person, page_errors, null_table, form_factor, stored={"motionSet": motion_set})

    played = null_table.play_until_the_declarer_takes_a_trick()

    assert played == CARDS_UNTIL_THE_DECIDING_TRICK_ENDS
    expect_the_result_only_after_the_last_trick_rested(watcher)
    assert null_table.result()["won"] is False
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_with_reduced_motion_a_null_lost_early_shows_its_deciding_trick_as_a_row_on_the_result(
    null_table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    watcher = open_watcher(open_person, page_errors, null_table, form_factor, moving=False, clock=False)

    null_table.play_until_the_declarer_takes_a_trick()

    expect_the_deciding_trick_as_a_row_on_the_result(watcher)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_page_opened_after_a_null_lost_early_shows_its_deciding_trick_as_a_row_on_the_result(
    null_table: PlayingTable,
    open_person: Callable[..., Page],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    null_table.play_until_the_declarer_takes_a_trick()

    watcher = open_watcher(open_person, page_errors, null_table, form_factor, clock=False)

    expect_the_deciding_trick_as_a_row_on_the_result(watcher)
    assert page_errors == []
