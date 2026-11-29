from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from skat.web.playing import TABLE_GIVE_UP_AGREE_SUFFIX, TABLE_GIVE_UP_SUFFIX, TABLE_SHORTEN_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import DeclaringTable, button_of, reload_and_wait
from tests.e2e.support.early_end import (
    CARDS_AFTER_TWO_TRICKS,
    NOTICE_MILLISECONDS,
    REQUEST,
    THREE_SECONDS_MILLISECONDS,
    expect_a_refused_tap_to_show_the_failure_note,
    expect_the_page_to_show_every_card_played,
)
from tests.e2e.support.hands import TURN_CHAIR, PlayingTable, deal_playing_table
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.result_card import CARD, listed, waiting_for
from tests.e2e.support.table_menu import close_table_menu, menu_button
from tests.e2e.support.tables import chair_of, open_table_with_options

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

ACCEPT = text(SOURCE_LANGUAGE, "table.accept")
PLAY_ON = text(SOURCE_LANGUAGE, "table.playOn")
SAID_NO = text(SOURCE_LANGUAGE, "table.saidNo")
NO_ANSWER_YET = text(SOURCE_LANGUAGE, "table.noAnswerYet")
COMMAND_FAILED = text(SOURCE_LANGUAGE, "table.commandFailed")
GIVE_UP = text(SOURCE_LANGUAGE, "table.giveUp")
SHORTEN = text(SOURCE_LANGUAGE, "table.shorten")
PLAY_OPEN = text(SOURCE_LANGUAGE, "table.playOpen")
GIVE_UP_SURE = text(SOURCE_LANGUAGE, "table.giveUpSure")
STAND_UP = text(SOURCE_LANGUAGE, "table.standUp")
WEITER = text(SOURCE_LANGUAGE, "table.weiter")
GIVEN_UP_STAMP = text(SOURCE_LANGUAGE, "result.givenUp")
BESIDE_THE_MENU = (4, 4)
CARDS_AFTER_ONE_TRICK = 3
KREUZ = text(SOURCE_LANGUAGE, "game.kreuz")


def wants_to_give_up(asker: str) -> str:
    return text(SOURCE_LANGUAGE, "table.wantsToGiveUp", name=asker)


@pytest.fixture
def deal_a_request(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> Callable[..., PlayingTable]:
    """A declared game after two tricks at which the declarer has asked to give up; every page shows the request."""

    def deal(form_factor: dict[str, Any], *, console: bool = True) -> PlayingTable:
        table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor, console=console)
        table.play_out(CARDS_AFTER_TWO_TRICKS)
        table.declaring.step(table.declarer_seat, TABLE_GIVE_UP_SUFFIX)
        for person in table.everyone:
            expect(person.locator(REQUEST)).to_be_visible()
        return table

    return deal


def playing_on(names: list[str]) -> str:
    return text(SOURCE_LANGUAGE, "table.playingOn", names=listed(names))


def refusal_notice(person: Page, names: list[str]) -> Locator:
    """The notice that the named opponents play on; without names, that anyone does."""
    return person.get_by_role("status").filter(has_text=playing_on(names).strip())


def failure_note(person: Page) -> Locator:
    return person.get_by_role("status").filter(has_text=COMMAND_FAILED)


def expect_no_refusal_notice(table: PlayingTable) -> None:
    for person in table.everyone:
        expect(refusal_notice(person, [])).to_have_count(0)


def expect_the_given_up_stamp(table: PlayingTable, giver_seat: int) -> None:
    for person in table.everyone:
        stamp = person.locator(f"{CARD} .stamp")
        expect(stamp).to_contain_text(GIVEN_UP_STAMP)
        expect(stamp.locator(".by")).to_have_text(table.names[giver_seat][0])


def opponents(table: PlayingTable) -> list[int]:
    return [seat for seat in table.pages if seat != table.declarer_seat]


def crosses(person: Page) -> Locator:
    """The marks on the page that a chair's person said no."""
    return person.get_by_title(SAID_NO, exact=True)


def crossed(person: Page, seat: int) -> Locator:
    return chair_of(person, seat).get_by_title(SAID_NO, exact=True)


def unanswered(person: Page) -> Locator:
    """The marks on the page that a chair's person has not answered yet."""
    return person.get_by_title(NO_ANSWER_YET, exact=True)


def expect_no_answer_to_give(person: Page) -> None:
    for answer in (ACCEPT, PLAY_ON):
        expect(button_of(person, answer)).to_have_count(0)


def expect_the_game_again(table: PlayingTable) -> None:
    for person in table.everyone:
        expect(person.locator(REQUEST)).to_have_count(0)
        expect(person.get_by_text(KREUZ, exact=True)).to_be_visible()
        expect(crosses(person)).to_have_count(0)


def expect_the_request_without_a_no(table: PlayingTable) -> None:
    asker = table.names[table.declarer_seat]
    first, second = opponents(table)
    for seat in (first, second):
        person = table.pages[seat]
        expect(person.get_by_text(wants_to_give_up(asker))).to_be_visible()
        expect(button_of(person, ACCEPT)).to_be_visible()
        expect(button_of(person, PLAY_ON)).to_be_visible()
    expect(table.watcher.get_by_text(wants_to_give_up(asker))).to_be_visible()
    expect_no_answer_to_give(table.watcher)
    declarer = table.pages[table.declarer_seat]
    expect(declarer.get_by_text(waiting_for([table.names[first], table.names[second]]))).to_be_visible()
    expect_no_answer_to_give(declarer)
    expect(unanswered(declarer)).to_have_count(2)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_request_shows_its_asker_to_everyone_and_the_answers_to_the_other_side(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_request(form_factor)

    expect_the_request_without_a_no(table)
    for person in table.everyone:
        expect(crosses(person)).to_have_count(0)
    assert page_errors == []


def test_a_no_puts_a_cross_on_its_chair_for_everyone_and_leaves_that_opponent_only_the_yes(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_request(PHONE)
    said_no, other = opponents(table)

    button_of(table.pages[said_no], PLAY_ON).click()

    for person in table.everyone:
        expect(crossed(person, said_no)).to_be_visible()
        expect(crosses(person)).to_have_count(1)
    expect(button_of(table.pages[said_no], ACCEPT)).to_be_visible()
    expect(button_of(table.pages[said_no], PLAY_ON)).to_have_count(0)
    expect(button_of(table.pages[other], PLAY_ON)).to_be_visible()
    declarer = table.pages[table.declarer_seat]
    expect(declarer.get_by_text(waiting_for([table.names[other]]))).to_be_visible()
    expect(unanswered(declarer)).to_have_count(1)
    assert page_errors == []


@pytest.mark.parametrize("who_says_yes", [0, 1], ids=["the one who said no", "the other opponent"])
def test_a_yes_after_a_no_ends_the_game_on_every_page(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str], who_says_yes: int
) -> None:
    table = deal_a_request(PHONE)
    said_no = opponents(table)[0]
    button_of(table.pages[said_no], PLAY_ON).click()
    expect(crossed(table.pages[said_no], said_no)).to_be_visible()

    button_of(table.pages[opponents(table)[who_says_yes]], ACCEPT).click()

    for person in table.everyone:
        expect(person.locator(CARD)).to_be_visible()
        expect(person.locator(REQUEST)).to_have_count(0)
    expect_the_given_up_stamp(table, table.declarer_seat)
    expect_no_refusal_notice(table)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_two_nos_show_every_page_one_notice_that_names_both_for_the_notice_time(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_request(form_factor)
    first, second = sorted(opponents(table))
    names = [table.names[first], table.names[second]]

    button_of(table.pages[first], PLAY_ON).click()
    expect(crossed(table.pages[second], first)).to_be_visible()
    button_of(table.pages[second], PLAY_ON).click()

    for person in table.everyone:
        expect(refusal_notice(person, names)).to_be_visible()
    expect_the_game_again(table)
    for person in table.everyone:
        expect(refusal_notice(person, names)).to_have_count(0, timeout=3 * NOTICE_MILLISECONDS)
    assert page_errors == []


def test_a_reload_after_the_second_no_shows_no_notice(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_request(PHONE)
    first, second = opponents(table)
    button_of(table.pages[first], PLAY_ON).click()
    expect(crossed(table.pages[second], first)).to_be_visible()
    button_of(table.pages[second], PLAY_ON).click()
    expect(refusal_notice(table.pages[first], [])).to_be_visible()

    reload_and_wait(table.pages[first])

    expect_the_game_again(table)
    expect(refusal_notice(table.pages[first], [])).to_have_count(0)
    assert page_errors == []


def test_a_chair_that_changes_hands_after_the_first_no_shows_no_refusal(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_request(PHONE)
    said_no, other = opponents(table)
    button_of(table.pages[said_no], PLAY_ON).click()
    expect(crossed(table.pages[other], said_no)).to_be_visible()

    table.stand_up_through_the_api(table.declarer_seat)

    stood_up = text(SOURCE_LANGUAGE, "table.standUpNotice", name=table.names[table.declarer_seat])
    for seat in (said_no, other):
        expect(table.pages[seat].get_by_role("status").filter(has_text=stood_up)).to_be_visible()
    expect_no_refusal_notice(table)
    assert page_errors == []


def test_two_nos_bring_the_game_line_back_and_the_crosses_go(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_request(PHONE)

    first, second = opponents(table)
    button_of(table.pages[first], PLAY_ON).click()
    expect(crossed(table.pages[second], first)).to_be_visible()
    button_of(table.pages[second], PLAY_ON).click()

    expect_the_game_again(table)
    assert page_errors == []


def test_a_card_takes_the_request_back_on_every_page(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_request(PHONE)
    button_of(table.pages[opponents(table)[0]], PLAY_ON).click()
    expect(crosses(table.watcher)).to_have_count(1)

    table.play_out(1)

    expect_the_game_again(table)
    expect_no_refusal_notice(table)
    assert page_errors == []


def test_a_reload_in_every_role_shows_the_request_as_it_stands(
    deal_a_request: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_request(PHONE)
    said_no, other = opponents(table)
    button_of(table.pages[said_no], PLAY_ON).click()
    expect(crossed(table.watcher, said_no)).to_be_visible()

    for person in table.everyone:
        reload_and_wait(person)

    asker = table.names[table.declarer_seat]
    for person in table.everyone:
        expect(crossed(person, said_no)).to_be_visible()
        expect(crosses(person)).to_have_count(1)
    expect(button_of(table.pages[said_no], ACCEPT)).to_be_visible()
    expect(button_of(table.pages[said_no], PLAY_ON)).to_have_count(0)
    expect(button_of(table.pages[other], PLAY_ON)).to_be_visible()
    expect(table.watcher.get_by_text(wants_to_give_up(asker))).to_be_visible()
    expect_no_answer_to_give(table.watcher)
    expect(table.pages[table.declarer_seat].get_by_text(waiting_for([table.names[other]]))).to_be_visible()
    assert page_errors == []


def test_an_answer_to_a_request_a_card_took_back_shows_the_failure_and_ends_nothing(
    deal_a_request: Callable[..., PlayingTable],
) -> None:
    # The browser logs the refused answer as a console error; that refusal is the point of this test.
    table = deal_a_request(PHONE, console=False)
    answering = table.pages[opponents(table)[0]]

    def play_a_card_first(route: Route) -> None:
        table.play_out(1)
        route.continue_()

    answering.route(f"**{table.declaring.api_path}{TABLE_GIVE_UP_AGREE_SUFFIX}", play_a_card_first)
    button_of(answering, ACCEPT).click()

    expect(failure_note(answering)).to_be_visible()
    expect_the_game_again(table)
    for person in table.everyone:
        expect(person.locator(CARD)).to_have_count(0)


OWN_CARDS = ".own-hand .card"


class PartnerAgreesTable(DeclaringTable):
    """A table opened through the API whose special rule wants the partner's yes to an opponent's give-up."""

    def _open_table(
        self, opener: Page, server: RunningServer, member_of: Callable[[Page], SeededMember], *, running_points: bool
    ) -> str:
        assert not running_points
        return open_table_with_options(
            opener, server, RawSession(server, member_of(opener)), {"give_up": {"partner_agrees": True}}
        )


def partner_of(table: PlayingTable, opponent: int) -> int:
    (partner,) = (seat for seat in opponents(table) if seat != opponent)
    return partner


@pytest.fixture
def deal_an_opponents_give_up(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> Callable[..., PlayingTable]:
    """A declared game after two tricks at a table whose partner must agree, at which an opponent gave up through the
    API; his partner's page, which plays through the page only, shows the request.
    """

    def deal(form_factor: dict[str, Any]) -> PlayingTable:
        table = deal_playing_table(
            open_person, e2e_server, member_of, page_errors, form_factor, declaring=PartnerAgreesTable
        )
        table.play_out(CARDS_AFTER_TWO_TRICKS)
        table.declaring.step(opponents(table)[0], TABLE_GIVE_UP_SUFFIX)
        expect(table.pages[partner_of(table, opponents(table)[0])].locator(REQUEST)).to_be_visible()
        return table

    return deal


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_opponents_give_up_shows_his_partner_the_two_answers_and_the_declarer_none(
    deal_an_opponents_give_up: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_opponents_give_up(form_factor)
    asker = opponents(table)[0]
    partner = table.pages[partner_of(table, asker)]
    declarer = table.pages[table.declarer_seat]

    expect(partner.get_by_text(wants_to_give_up(table.names[asker]))).to_be_visible()
    expect(button_of(partner, ACCEPT)).to_be_visible()
    expect(button_of(partner, PLAY_ON)).to_be_visible()
    expect(declarer.get_by_text(wants_to_give_up(table.names[asker]))).to_be_visible()
    expect_no_answer_to_give(declarer)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_partners_yes_ends_the_game_on_every_page_with_the_result_and_no_request_and_no_card(
    deal_an_opponents_give_up: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_opponents_give_up(form_factor)
    partner = table.pages[partner_of(table, opponents(table)[0])]
    expect(partner.locator(OWN_CARDS).first).to_be_visible()

    button_of(partner, ACCEPT).click()

    for person in table.everyone:
        expect(person.locator(CARD)).to_be_visible()
        expect(person.locator(REQUEST)).to_have_count(0)
        expect(person.locator(OWN_CARDS)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_partners_no_keeps_the_game_going_with_his_cards_in_hand(
    deal_an_opponents_give_up: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_an_opponents_give_up(form_factor)
    partner = table.pages[partner_of(table, opponents(table)[0])]

    button_of(partner, PLAY_ON).click()

    expect_the_game_again(table)
    expect(partner.locator(OWN_CARDS).first).to_be_visible()
    for person in table.everyone:
        expect(person.locator(CARD)).to_have_count(0)
    assert page_errors == []


def test_after_a_yes_the_given_up_card_takes_the_next_hand_with_weiter(
    deal_an_opponents_give_up: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_an_opponents_give_up(PHONE)
    asker = opponents(table)[0]

    button_of(table.pages[partner_of(table, asker)], ACCEPT).click()

    expect_the_given_up_stamp(table, asker)
    for person in table.pages.values():
        button_of(person, WEITER).click()
    for person in table.everyone:
        expect(person.locator(CARD)).to_have_count(0)
    for person in table.pages.values():
        expect(person.locator(OWN_CARDS)).to_have_count(10)
    assert page_errors == []


def tap_give_up_twice(person: Page) -> None:
    """The first tap on the menu's row arms it, the second confirms."""
    menu_button(person, GIVE_UP).click()
    menu_button(person, GIVE_UP_SURE).click()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_every_seated_menu_holds_aufgeben_aufstehen_and_its_own_game_row_and_the_strip_and_the_watcher_have_none(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)

    for seat, person in table.pages.items():
        rows = (GIVE_UP, STAND_UP, SHORTEN if seat == table.declarer_seat else PLAY_OPEN)
        for row in rows:
            expect(menu_button(person, row)).to_be_visible()
        close_table_menu(person)
        for row in rows:
            expect(button_of(person, row)).to_have_count(0)
    expect(menu_button(table.watcher, GIVE_UP)).to_have_count(0)
    assert page_errors == []


def test_the_armed_key_runs_out_after_three_seconds_and_sends_nothing(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    person = table.pages[table.declarer_seat]

    menu_button(person, GIVE_UP).click()

    expect(menu_button(person, GIVE_UP_SURE)).to_be_visible()
    expect(menu_button(person, GIVE_UP)).to_be_visible(timeout=3 * THREE_SECONDS_MILLISECONDS)
    assert table.view(table.declarer_seat)["hand"]["playing"]["give_up"] is None
    assert page_errors == []


def test_a_tap_elsewhere_a_reload_and_a_newer_version_each_put_the_armed_key_back(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    person = table.pages[table.declarer_seat]

    menu_button(person, GIVE_UP).click()
    person.mouse.click(*BESIDE_THE_MENU)
    expect(menu_button(person, GIVE_UP)).to_be_visible()

    menu_button(person, GIVE_UP).click()
    reload_and_wait(person)
    expect(menu_button(person, GIVE_UP)).to_be_visible()

    menu_button(person, GIVE_UP).click()
    table.play_out(1)
    expect(person.locator(TURN_CHAIR)).not_to_have_attribute("data-seat", str(table.seat_at["forehand"]))
    expect(menu_button(person, GIVE_UP)).to_be_visible()
    assert page_errors == []


@pytest.mark.parametrize("played", [0, CARDS_AFTER_ONE_TRICK], ids=["ten cards", "nine cards"])
def test_the_declarers_second_tap_with_nine_or_ten_cards_ends_the_game_at_once_on_every_page(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], played: int
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(played)
    declarer = table.pages[table.declarer_seat]
    expect_the_page_to_show_every_card_played(declarer, played)

    tap_give_up_twice(declarer)

    for person in table.everyone:
        expect(person.locator(CARD)).to_be_visible()
        expect(person.locator(REQUEST)).to_have_count(0)
    expect_the_given_up_stamp(table, table.declarer_seat)
    assert page_errors == []


def test_the_declarers_second_tap_with_fewer_cards_asks_the_opponents_with_the_request_plaque(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(CARDS_AFTER_TWO_TRICKS)
    declarer = table.pages[table.declarer_seat]
    expect_the_page_to_show_every_card_played(declarer, CARDS_AFTER_TWO_TRICKS)

    tap_give_up_twice(declarer)

    expect_the_request_without_a_no(table)
    for person in table.everyone:
        expect(person.locator(CARD)).to_have_count(0)
    assert page_errors == []


def test_an_opponents_second_tap_ends_the_game_at_once_for_his_side_on_every_page_and_asks_nobody(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    table.play_out(CARDS_AFTER_TWO_TRICKS)
    asker = opponents(table)[0]
    expect_the_page_to_show_every_card_played(table.pages[asker], CARDS_AFTER_TWO_TRICKS)

    tap_give_up_twice(table.pages[asker])

    for person in table.everyone:
        expect(person.locator(CARD)).to_be_visible()
        expect(person.locator(REQUEST)).to_have_count(0)
    expect_the_given_up_stamp(table, asker)
    assert page_errors == []


def test_a_tap_while_the_request_of_the_other_side_stands_is_refused_and_shows_the_failure_note(
    deal_a_game: Callable[..., PlayingTable],
) -> None:
    # The browser logs the refused give-up as a console error; that refusal is the point of this test.
    table = deal_a_game(PHONE, console=False)
    table.play_out(CARDS_AFTER_TWO_TRICKS)
    table.declaring.step(table.declarer_seat, TABLE_GIVE_UP_SUFFIX)
    for person in table.everyone:
        expect(person.locator(REQUEST)).to_be_visible()
    opponent = table.pages[opponents(table)[0]]

    tap_give_up_twice(opponent)

    expect(failure_note(opponent)).to_be_visible()
    expect(menu_button(opponent, GIVE_UP)).to_be_enabled()
    expect_the_request_without_a_no(table)


@pytest.mark.parametrize(
    ("suffix", "row", "tap", "shown_once_taken"),
    [
        pytest.param(TABLE_GIVE_UP_SUFFIX, GIVE_UP, tap_give_up_twice, CARD, id="give up"),
        pytest.param(
            TABLE_SHORTEN_SUFFIX, SHORTEN, lambda person: menu_button(person, SHORTEN).click(), REQUEST, id="shorten"
        ),
    ],
)
def test_a_tap_that_the_table_refuses_shows_the_failure_note_and_offers_the_key_again(
    deal_a_game: Callable[..., PlayingTable],
    suffix: str,
    row: str,
    tap: Callable[[Page], None],
    shown_once_taken: str,
) -> None:
    # The browser logs the refused command as a console error; that refusal is the point of this test.
    table = deal_a_game(PHONE, console=False)
    declarer = table.pages[table.declarer_seat]

    expect_a_refused_tap_to_show_the_failure_note(
        declarer, f"{table.declaring.api_path}{suffix}", lambda: tap(declarer)
    )
    expect(menu_button(declarer, row)).to_be_enabled()
    expect(declarer.locator(shown_once_taken)).to_have_count(0)


def test_a_chair_left_open_takes_the_key_from_every_bar(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)
    standing = opponents(table)[0]
    others = [table.pages[seat] for seat in table.pages if seat != standing]

    table.stand_up_through_the_api(standing)

    for person in others:
        expect(menu_button(person, GIVE_UP)).to_have_count(0)
    assert page_errors == []
