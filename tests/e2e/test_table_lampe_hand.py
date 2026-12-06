"""What the new look „Unter der Lampe“ draws of the own hand and of the game's plaque before its family's other
regions turn on: the plaque of a game, of a Ramsch and of the waits, what the card led asks to follow, a card on its
way, and where the result sheet stands and how the table says the result; and what the trick's felt shows that
today's surface does not: the game's sign, the word for a trick the viewer takes and the plaque in the header's badge.

The module runs on `lampe` alone. When `lampe` draws the regions of the modules that prove these on today's surface
(`test_table_declaring`, `test_table_kontra_first`, `test_table_bock`, `test_table_ramsch_stage`,
`test_table_stand_mid_hand`), its tests fold into them and the module goes.
"""

import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, Route, expect

from skat.web.declaration_tokens import GAME_TOKENS
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.pushing import TABLE_PUSHING_GRAND_HAND_SUFFIX
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import dealt_table
from tests.e2e.support.bock import BockTable
from tests.e2e.support.declaring import CARDS_IN_A_HAND, PLAYS, button_of, reload_and_wait
from tests.e2e.support.hands import (
    PlayingTable,
    deal_playing_table,
    felt_cards,
    own_cards,
    plaque_of,
    playable_cards,
    tap,
)
from tests.e2e.support.kontra import (
    ContestedTable,
    FirstCardTable,
    kontra_sayer,
    say_kontra_as_an_opponent,
    says_kontra,
    stamp,
)
from tests.e2e.support.lampe import (
    RECORD_THE_ANNOUNCEMENT,
    announced,
    announcement,
    chair,
    expect_the_header_and_the_own_chair_in_the_viewport,
    expect_the_own_chair_in_view,
    game_sign,
    header_plaque,
    last_trick_key,
    role_marks,
    trick_for_you,
)
from tests.e2e.support.page_states import status_line
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.ramsch_stage import deal, factor, pushes
from tests.e2e.support.result_card import result_card, result_heading, weiter_key
from tests.e2e.support.tables import (
    KEEP_THE_STREAMS,
    RECONNECT_MILLISECONDS,
    drop_the_streams,
    expect_the_turn_at,
)
from tests.support.played_game import CARDS_IN_A_GAME

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.declaring import DeclaringTable
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

DEFENDS = text(SOURCE_LANGUAGE, "table.defends")
CARDS_IN_A_TRICK = 3
FOLLOW = re.compile(
    "^("
    + text(SOURCE_LANGUAGE, "play.followTrump")
    + "|"
    + re.escape(text(SOURCE_LANGUAGE, "play.followSuit", suit="SUIT")).replace("SUIT", r"\S+")
    + ")$"
)
KONTRA = text(SOURCE_LANGUAGE, "kontra.kontra")
RE = text(SOURCE_LANGUAGE, "kontra.re")
RAMSCH = text(SOURCE_LANGUAGE, "table.ramsch")
GRAND = text(SOURCE_LANGUAGE, "game.grand")
KREUZ = text(SOURCE_LANGUAGE, "game.kreuz")
TRICK_FOR_YOU = text(SOURCE_LANGUAGE, "play.trickForYou")
LAST_TRICK = text(SOURCE_LANGUAGE, "play.lastTrick")
ANY_PUSH_COUNT = re.compile(re.escape(text(SOURCE_LANGUAGE, "table.pushCount", count=7)).replace("7", r"\d+"))
ANY_FACTOR = re.compile(text(SOURCE_LANGUAGE, "table.pushFactor", factor=r"\d"))
LONG_AFTER_THE_RESULT_WAS_SAID_MILLISECONDS = 60_000
# A short step of the page's clock, and a run far past any timed moment the page holds.
A_SHORT_WHILE_MILLISECONDS = 100
FAR_PAST_ANY_TIMED_MOMENT_MILLISECONDS = 60_000
RECONNECTING = text(SOURCE_LANGUAGE, "table.reconnecting")


def leading_pages(table: PlayingTable) -> tuple[Page, Page]:
    """The pages of the forehand, who leads, and of the middlehand, who answers."""
    return table.pages[table.seat_at["forehand"]], table.pages[table.seat_at["middlehand"]]


@pytest.mark.parametrize(
    ("declaration", "name", "announcement"),
    [
        pytest.param(
            {"game": "herz", "hand": True, "ouvert": False, "announcement": "schneider"},
            text(SOURCE_LANGUAGE, "game.handName", game=text(SOURCE_LANGUAGE, "game.herz")),
            text(SOURCE_LANGUAGE, "game.announcedSchneider"),
            id="a-suit-game-played-from-the-hand-and-announced-schneider",
        ),
        pytest.param(
            {"game": "null", "hand": True, "ouvert": False, "announcement": "none"},
            text(SOURCE_LANGUAGE, "game.handName", game=text(SOURCE_LANGUAGE, "game.null")),
            None,
            id="a-null-game-played-from-the-hand-has-no-sign-and-no-announcement",
        ),
        pytest.param(
            {"game": "grand", "hand": True, "ouvert": True, "announcement": "schwarz"},
            text(SOURCE_LANGUAGE, "game.ouvertName", game=GRAND),
            None,
            id="an-ouvert-game-names-its-level-and-announces-nothing",
        ),
    ],
)
def test_every_viewer_reads_the_game_with_its_levels_and_who_plays_it_at_which_bid(
    deal_a_declaring_table: Callable[..., DeclaringTable],
    page_errors: list[str],
    declaration: dict[str, object],
    name: str,
    announcement: str | None,
) -> None:
    declaring = deal_a_declaring_table(PHONE)
    # The declarer declares at once, as a hand game: no skat is taken.
    declaring.declare_through_the_api(action="declare", **declaration)
    table = PlayingTable(declaring, None)
    plays = text(
        SOURCE_LANGUAGE,
        "table.playsValue",
        name=declaring.name_of_the_declarer(),
        value=str(declaring.bid_value()),
    )

    for person in table.everyone:
        plaque = plaque_of(person)
        expect(plaque).to_contain_text(name)
        expect(plaque).to_contain_text(plays)
        if announcement is None:
            expect(plaque).not_to_contain_text(text(SOURCE_LANGUAGE, "game.announcedSchneider"))
        else:
            expect(plaque).to_contain_text(announcement)
    assert page_errors == []


def expect_every_chair_to_name_its_role(people: list[Page], declarer_seat: int) -> None:
    """The declarer's chair names „spielt“ and the two others „Gegenspiel“ on every page, each with its mark."""
    for person in people:
        for seat in (1, 2, 3):
            word = PLAYS if seat == declarer_seat else DEFENDS
            expect(chair(person, seat)).to_have_accessible_name(re.compile(f", {re.escape(word)}(,|$)"))
            expect(role_marks(chair(person, seat))).to_have_text(word)


def test_every_chair_names_who_plays_and_who_defends_from_the_auctions_end_through_the_result(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str]
) -> None:
    declaring = deal_a_declaring_table(PHONE)
    everyone = [*declaring.people.values(), declaring.watcher]
    expect_every_chair_to_name_its_role(everyone, declaring.declarer_seat)

    table = PlayingTable(declaring, "kreuz")
    expect_every_chair_to_name_its_role(table.everyone, table.declarer_seat)

    table.play_out(CARDS_IN_A_GAME)
    for person in table.everyone:
        expect(result_card(person)).to_be_visible()
    expect_every_chair_to_name_its_role(table.everyone, table.declarer_seat)
    assert page_errors == []


def test_no_chair_names_a_role_in_a_ramsch(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE)

    for person in table.everyone:
        expect(role_marks(person)).to_have_count(0)

    table.play_the_first_card_after_two_pushes()

    for person in table.everyone:
        expect(role_marks(person)).to_have_count(0)
    assert page_errors == []


def test_the_first_card_waits_on_the_plaque_and_a_kontra_word_stands_with_its_factor(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, declaring=FirstCardTable)
    forehand, _ = leading_pages(table)
    waits = text(SOURCE_LANGUAGE, "kontra.firstCardWaits", names="").strip()

    for person in table.everyone:
        expect(plaque_of(person)).to_contain_text(waits)
    expect(plaque_of(forehand)).to_contain_text(text(SOURCE_LANGUAGE, "kontra.you"))
    expect(playable_cards(forehand)).to_have_count(0)

    say_kontra_as_an_opponent(table)

    kontra_with_factor = re.compile(rf"{KONTRA}\s*×\s*2")
    for person in table.everyone:
        expect(plaque_of(person)).to_contain_text(kontra_with_factor)
    assert page_errors == []


def test_every_viewer_reads_each_word_at_its_sayers_chair_and_a_reload_leaves_them_standing(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE, declaring=ContestedTable)
    declarer = table.names[table.declarer_seat]
    button_of(says_kontra(table), KONTRA).click()
    button_of(table.pages[table.declarer_seat], RE).click()

    for person in table.everyone:
        expect(stamp(person, kontra_sayer(table), KONTRA)).to_be_visible()
        expect(stamp(person, declarer, RE)).to_be_visible()
    reload_and_wait(table.watcher)

    expect(stamp(table.watcher, kontra_sayer(table), KONTRA)).to_be_visible()
    expect(stamp(table.watcher, declarer, RE)).to_be_visible()
    assert page_errors == []


def test_every_viewer_reads_the_bock_factor_of_a_bock_game_on_the_plaque(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, declaring=BockTable)
    bock_factor = table.view(table.declarer_seat)["bock"]["factor"]

    for person in table.everyone:
        expect(plaque_of(person)).to_contain_text(text(SOURCE_LANGUAGE, "bock.factor", factor=str(bock_factor)))
    assert page_errors == []


def test_the_ramsch_plaque_names_who_chooses_and_counts_the_pushes_with_their_factor(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE)
    chooses = text(SOURCE_LANGUAGE, "table.chooses", name=table.name_of("forehand"))
    on_turn = table.pages[table.seat_of("forehand")]

    for person in table.everyone:
        plaque = plaque_of(person)
        expect(plaque).to_contain_text(RAMSCH)
        expect(plaque).not_to_contain_text(ANY_PUSH_COUNT)
        expect(plaque).not_to_contain_text(ANY_FACTOR)
        if person is on_turn:
            expect(plaque).not_to_contain_text(chooses)
        else:
            expect(plaque).to_contain_text(chooses)

    table.push("forehand")

    for person in table.everyone:
        expect(plaque_of(person)).to_contain_text(pushes(1))
        expect(plaque_of(person)).to_contain_text(factor(2))
    assert page_errors == []


def test_a_table_that_does_not_double_counts_the_pushes_on_the_plaque_without_a_factor(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE, rule="no-doubling")

    table.push("forehand")
    table.push("middlehand")

    for person in table.everyone:
        expect(plaque_of(person)).to_contain_text(pushes(2))
        expect(plaque_of(person)).not_to_contain_text(ANY_FACTOR)
    assert page_errors == []


def test_a_grand_hand_declared_instead_of_the_ramsch_shows_its_bid_on_the_plaque(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE, grand_hand="allowed")

    table.step(table.seat_of("forehand"), TABLE_PUSHING_GRAND_HAND_SUFFIX)

    value = table.view(1)["hand"]["auction"]["declared"]["value"]
    for person in table.everyone:
        plaque = plaque_of(person)
        expect(plaque).to_contain_text(text(SOURCE_LANGUAGE, "game.handName", game=GRAND))
        expect(plaque).to_contain_text(text(SOURCE_LANGUAGE, "table.bidValue", value=str(value)))
        expect(plaque).not_to_contain_text(RAMSCH)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_own_chair_stays_in_view_above_the_hand_while_bidding_and_playing(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    bidding = dealt_table(open_person, e2e_server, page_errors, form_factor)
    for person in (bidding.forehand, bidding.middlehand, bidding.rearhand):
        expect(own_cards(person)).to_have_count(CARDS_IN_A_HAND)
        expect_the_own_chair_in_view(person)

    playing = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    for person in playing.pages.values():
        expect(own_cards(person)).to_have_count(CARDS_IN_A_HAND)
        expect_the_own_chair_in_view(person)

    playing.leave_the_last_trick_on_the_felt()
    playing.play_out(CARDS_IN_A_TRICK + 1)
    for person in playing.pages.values():
        expect(felt_cards(person)).to_have_count(1)
        expect_the_header_and_the_own_chair_in_the_viewport(person)
    assert page_errors == []


def test_the_game_stands_as_a_sign_on_the_felt_and_in_the_header_and_the_taker_reads_the_word_for_the_trick(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE)
    assert table.game is not None
    table.leave_the_last_trick_on_the_felt()

    table.play_out(CARDS_IN_A_TRICK)

    taker = table.playing()["last_trick"]["taker_seat"]
    for person in table.everyone:
        expect(game_sign(person)).to_have_attribute("data-sign", GAME_TOKENS[table.game])
        expect(header_plaque(person)).to_contain_text(KREUZ)
        if person is table.pages[taker]:
            expect(trick_for_you(person)).to_have_text(TRICK_FOR_YOU)
        else:
            expect(trick_for_you(person)).to_have_count(0)

    table.play_out(1)

    expect(trick_for_you(table.pages[taker])).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_last_trick_key_waits_for_a_trick_in_a_pile_and_its_sheet_closes_by_itself(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    for person in table.everyone:
        expect(last_trick_key(person)).to_be_disabled()

    table.play_out(CARDS_IN_A_TRICK)

    for person in table.everyone:
        expect(last_trick_key(person)).to_be_enabled()
        person.clock.install()
        person.clock.pause_at(datetime.now(UTC) + timedelta(seconds=1))
        sheet = person.get_by_role("dialog", name=LAST_TRICK, exact=True)

        last_trick_key(person).click()

        expect(sheet).to_have_count(1)
        person.clock.run_for(A_SHORT_WHILE_MILLISECONDS)
        expect(sheet).to_have_count(1)
        person.clock.run_for(FAR_PAST_ANY_TIMED_MOMENT_MILLISECONDS)
        expect(sheet).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_room_stays_put_when_a_card_gets_the_focus_or_a_tap(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    forehand, _ = leading_pages(table)
    first, second = playable_cards(forehand).nth(0), playable_cards(forehand).nth(1)

    first.focus()
    expect_the_header_and_the_own_chair_in_the_viewport(forehand)
    tap(second)
    expect(second).to_have_attribute("aria-pressed", "true")
    expect_the_header_and_the_own_chair_in_the_viewport(forehand)
    assert page_errors == []


def test_the_player_on_turn_reads_what_to_follow_and_may_play_only_what_the_rules_allow(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE)
    forehand, middlehand = leading_pages(table)
    expect(forehand.get_by_text(FOLLOW)).to_have_count(0)

    table.play_through_the_api(table.a_lead_the_middlehand_must_follow())

    expect(middlehand.get_by_text(FOLLOW)).to_be_visible()
    expect(playable_cards(middlehand)).to_have_count(len(table.legal_cards(table.seat_at["middlehand"])))
    expect(forehand.get_by_text(FOLLOW)).to_have_count(0)
    assert page_errors == []


def test_a_card_on_its_way_takes_no_tap_until_the_table_answers(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE)
    forehand, _ = leading_pages(table)
    held: list[Route] = []

    def hold(route: Route) -> None:
        held.append(route)

    forehand.route(re.compile(re.escape(TABLE_CARD_SUFFIX) + "$"), hold)
    card = playable_cards(forehand).first
    tap(card)
    tap(card)

    expect(card).to_be_disabled()
    expect(own_cards(forehand)).to_have_count(CARDS_IN_A_HAND)

    held[0].continue_()

    expect(own_cards(forehand)).to_have_count(CARDS_IN_A_HAND - 1)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_result_sheet_leaves_the_header_and_the_own_chair_in_view_and_its_key_within_reach(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor)
    table.play_out(CARDS_IN_A_GAME)

    for person in table.pages.values():
        expect(result_card(person)).to_be_visible()
        expect(weiter_key(person)).to_be_in_viewport()
        expect_the_header_and_the_own_chair_in_the_viewport(person)
    assert page_errors == []


def test_a_page_that_watched_the_result_appear_says_it_once_and_a_page_that_opens_on_it_says_nothing(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE)
    for person in table.everyone:
        person.clock.install()
    table.play_out(CARDS_IN_A_GAME)

    for person in table.everyone:
        expect(result_card(person)).to_be_visible()
        person.clock.pause_at(datetime.now(UTC) + timedelta(seconds=1))
        expect(announcement(person)).to_have_count(1)
        expect(announcement(person)).to_contain_text(result_heading(person).inner_text())
    for person in table.everyone:
        person.clock.run_for(LONG_AFTER_THE_RESULT_WAS_SAID_MILLISECONDS)
        expect(announcement(person)).to_have_text("")
    arriving = table.watcher.context.new_page()
    arriving.goto(table.watcher.url)
    expect(result_card(arriving)).to_be_visible()
    expect(announcement(arriving)).to_have_text("")
    assert page_errors == []


def test_a_result_the_page_said_is_not_said_again_when_its_stream_drops_and_returns(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    expected_request_failures: list[str],
) -> None:
    # The stream the page's own retry opens again may meet a refusal the browser logs, so only script errors count.
    expected_request_failures.append(f"{e2e_server.base_url}{TABLES_PATH}/")
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, console=False)
    watching = table.watcher.context.new_page()
    watching.add_init_script(KEEP_THE_STREAMS)
    watching.goto(table.watcher.url)
    expect_the_turn_at(watching, table.seat_at["forehand"])
    watching.evaluate(RECORD_THE_ANNOUNCEMENT)
    watching.clock.install()

    table.play_out(CARDS_IN_A_GAME)

    expect(result_card(watching)).to_be_visible()
    watching.clock.pause_at(datetime.now(UTC) + timedelta(seconds=1))
    said = announced(watching)
    assert len(said) == 1
    watching.clock.run_for(LONG_AFTER_THE_RESULT_WAS_SAID_MILLISECONDS)
    expect(announcement(watching)).to_have_text("")
    watching.clock.resume()

    drop_the_streams(watching)

    expect(status_line(watching)).to_have_text(RECONNECTING)
    expect(status_line(watching)).to_have_text("", timeout=RECONNECT_MILLISECONDS)
    expect(result_card(watching)).to_be_visible()
    assert announced(watching) == said
    assert page_errors == []
