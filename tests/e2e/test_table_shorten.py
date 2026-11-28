from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.playing import TABLE_SHORTEN_SUFFIX
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import DeclaringTable, button_of, reload_and_wait
from tests.e2e.support.early_end import (
    CARDS_AFTER_TWO_TRICKS,
    NOTICE_MILLISECONDS,
    OPEN_CARDS,
    REQUEST,
    expect_a_refused_tap_to_show_the_failure_note,
    expect_the_page_to_show_every_card_played,
    expect_the_stamp,
    opponents,
)
from tests.e2e.support.hands import PlayingTable, deal_playing_table
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.result_card import waiting_for
from tests.e2e.support.table_menu import close_table_menu, menu_button
from tests.e2e.support.tables import chair_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

YES = text(SOURCE_LANGUAGE, "table.yes")
NO = text(SOURCE_LANGUAGE, "table.no")
SHORTEN = text(SOURCE_LANGUAGE, "table.shorten")
DEMANDS_SCHNEIDER = text(SOURCE_LANGUAGE, "table.demands", level=text(SOURCE_LANGUAGE, "result.levelSchneider"))
SAID_YES = text(SOURCE_LANGUAGE, "table.saidYes")
SAID_NO = text(SOURCE_LANGUAGE, "table.saidNo")
NO_ANSWER_YET = text(SOURCE_LANGUAGE, "table.noAnswerYet")
GIVE_UP = text(SOURCE_LANGUAGE, "table.giveUp")
OPEN_FOR_ALL = text(SOURCE_LANGUAGE, "table.openForAll")
TRICK_POINTS = text(SOURCE_LANGUAGE, "result.trickPoints")


def tap_the_shorten_row(person: Page) -> None:
    """The shorten row of the menu, opened first and tapped once: it asks nothing a second time."""
    row = menu_button(person, SHORTEN)
    expect(row).to_be_enabled()
    row.click()


@pytest.fixture
def deal_a_shortening(deal_a_game: Callable[..., PlayingTable]) -> Callable[..., PlayingTable]:
    """A declared game after two tricks at which the declarer shortened by the row in his menu."""

    def deal(form_factor: dict[str, Any], *, console: bool = True) -> PlayingTable:
        table = deal_a_game(form_factor, console=console)
        table.play_out(CARDS_AFTER_TWO_TRICKS)
        declarer = table.pages[table.declarer_seat]
        expect_the_page_to_show_every_card_played(declarer, CARDS_AFTER_TWO_TRICKS)
        tap_the_shorten_row(declarer)
        for person in table.everyone:
            expect(person.locator(REQUEST)).to_be_visible()
        return table

    return deal


def wants_to_shorten(asker: str) -> str:
    return text(SOURCE_LANGUAGE, "table.wantsToShorten", name=asker)


def said_no_playing_on(name: str) -> str:
    return text(SOURCE_LANGUAGE, "table.saidNoPlayingOn", name=name)


def says(table: PlayingTable, seat: int, answer: str) -> None:
    button_of(table.pages[seat], answer).click()


def refusal_notice(person: Page, refuser: str) -> Locator:
    """The notice that the refuser said no and play goes on."""
    return person.get_by_role("status").filter(has_text=said_no_playing_on(refuser))


def crosses(person: Page) -> Locator:
    """The marks on the page that a chair's person said no."""
    return person.get_by_title(SAID_NO, exact=True)


def answer_mark(person: Page, seat: int, answer: str) -> Locator:
    """The mark on the seat's chair that names its person's answer."""
    return chair_of(person, seat).get_by_title(answer, exact=True)


def unanswered(person: Page) -> Locator:
    """The marks on the page that a chair's person has not answered yet."""
    return person.get_by_title(NO_ANSWER_YET, exact=True)


def expect_no_answer_to_give(person: Page) -> None:
    for answer in (YES, NO):
        expect(button_of(person, answer)).to_have_count(0)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_shortening_names_the_declarer_to_everyone_and_asks_each_opponent_yes_or_no(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_shortening(form_factor)
    asker = table.names[table.declarer_seat]
    first, second = opponents(table)

    for seat in (first, second):
        person = table.pages[seat]
        expect(person.get_by_text(wants_to_shorten(asker))).to_be_visible()
        expect(button_of(person, YES)).to_be_visible()
        expect(button_of(person, NO)).to_be_visible()
    expect(table.watcher.get_by_text(wants_to_shorten(asker))).to_be_visible()
    expect_no_answer_to_give(table.watcher)
    declarer = table.pages[table.declarer_seat]
    expect(declarer.get_by_text(waiting_for([table.names[first], table.names[second]]))).to_be_visible()
    expect_no_answer_to_give(declarer)
    expect(unanswered(declarer)).to_have_count(2)
    for person in table.everyone:
        expect(person.locator(OPEN_CARDS)).to_have_count(0)
    assert page_errors == []


def test_both_opponents_saying_yes_ends_the_game_with_the_shortened_stamp_and_no_eyes(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_shortening(PHONE)
    first, second = opponents(table)

    says(table, first, YES)
    for person in table.everyone:
        expect(answer_mark(person, first, SAID_YES)).to_be_visible()
    says(table, second, YES)

    expect_the_stamp(table, "result.shortened", table.declarer_seat)
    for person in table.everyone:
        expect(person.get_by_role("group", name=TRICK_POINTS, exact=True)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_one_no_opens_the_declarers_cards_to_everyone_crosses_the_refuser_and_tells_that_play_goes_on(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_shortening(form_factor)
    refuser, other = opponents(table)

    says(table, refuser, NO)

    for seat, person in table.pages.items():
        if seat == table.declarer_seat:
            expect(person.get_by_title(OPEN_FOR_ALL, exact=True)).to_be_visible()
        else:
            expect(person.locator(OPEN_CARDS)).to_have_count(1)
        expect(person.locator(REQUEST)).to_have_count(0)
    expect(table.watcher.locator(OPEN_CARDS)).to_have_count(1)
    for person in table.everyone:
        expect(refusal_notice(person, table.names[refuser])).to_be_visible()
        expect(answer_mark(person, refuser, SAID_NO)).to_be_visible()
        expect(answer_mark(person, other, SAID_NO)).to_have_count(0)
    for person in table.everyone:
        expect(refusal_notice(person, table.names[refuser])).to_have_count(0, timeout=3 * NOTICE_MILLISECONDS)
    assert page_errors == []


def test_a_reload_after_a_no_keeps_the_open_cards_and_the_cross_and_shows_no_notice(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_shortening(PHONE)
    refuser, _ = opponents(table)
    says(table, refuser, NO)
    expect(refusal_notice(table.watcher, table.names[refuser])).to_be_visible()

    for person in table.everyone:
        reload_and_wait(person)

    for person in table.everyone:
        expect(answer_mark(person, refuser, SAID_NO)).to_be_visible()
        expect(refusal_notice(person, table.names[refuser])).to_have_count(0)
    expect(table.watcher.locator(OPEN_CARDS)).to_have_count(1)
    assert page_errors == []


def test_a_new_request_after_a_no_does_not_show_the_old_no(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_shortening(PHONE)
    refuser, other = opponents(table)
    declarer = table.pages[table.declarer_seat]
    says(table, refuser, NO)
    expect(answer_mark(declarer, refuser, SAID_NO)).to_be_visible()

    tap_the_shorten_row(declarer)

    for person in table.everyone:
        expect(person.locator(REQUEST)).to_be_visible()
        expect(crosses(person)).to_have_count(0)
    expect(unanswered(declarer)).to_have_count(2)
    expect(table.pages[refuser].get_by_text(wants_to_shorten(table.names[table.declarer_seat]))).to_be_visible()
    expect(button_of(table.pages[refuser], YES)).to_be_visible()
    expect(button_of(table.pages[other], NO)).to_be_visible()
    assert page_errors == []


def test_the_declarer_and_a_watcher_read_who_said_yes_and_who_is_awaited(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_shortening(PHONE)
    first, second = opponents(table)

    says(table, first, YES)

    declarer = table.pages[table.declarer_seat]
    expect(declarer.get_by_text(waiting_for([table.names[second]]))).to_be_visible()
    expect(unanswered(declarer)).to_have_count(1)
    watcher = table.watcher
    expect(watcher.get_by_text(wants_to_shorten(table.names[table.declarer_seat]))).to_be_visible()
    expect(answer_mark(watcher, first, SAID_YES)).to_be_visible()
    expect(answer_mark(watcher, second, NO_ANSWER_YET)).to_be_visible()
    expect_no_answer_to_give(watcher)
    expect(button_of(table.pages[first], NO)).to_be_visible()
    expect(button_of(table.pages[first], YES)).to_have_count(0)
    expect(button_of(table.pages[second], YES)).to_be_visible()
    assert page_errors == []


def test_a_reload_in_every_role_and_a_reconnect_keep_the_standing_request(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    expected_request_failures: list[str],
) -> None:
    # The streams the test cuts are the console errors the browser logs, so only script errors are recorded; the
    # page's lazily loaded chunks still in flight when the connection is cut fail with it.
    expected_request_failures.extend([f"{e2e_server.base_url}{TABLES_PATH}/", f"{e2e_server.base_url}/_app/"])
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, console=False)
    table.play_out(CARDS_AFTER_TWO_TRICKS)
    table.declaring.step(table.declarer_seat, TABLE_SHORTEN_SUFFIX)
    first, second = opponents(table)
    for person in table.everyone:
        expect(person.locator(REQUEST)).to_be_visible()

    for person in table.everyone:
        reload_and_wait(person)
        expect(person.locator(REQUEST)).to_be_visible()
    watcher = table.watcher
    watcher.context.set_offline(True)
    watcher.context.set_offline(False)

    asker = table.names[table.declarer_seat]
    expect(watcher.get_by_text(wants_to_shorten(asker))).to_be_visible()
    expect(button_of(table.pages[first], YES)).to_be_visible()
    expect(button_of(table.pages[second], NO)).to_be_visible()
    waiting = waiting_for([table.names[first], table.names[second]])
    expect(table.pages[table.declarer_seat].get_by_text(waiting)).to_be_visible()


def test_a_card_takes_the_request_back_on_every_page(
    deal_a_shortening: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_shortening(PHONE)

    table.play_out(1)

    for person in table.everyone:
        expect(person.locator(REQUEST)).to_have_count(0)
        expect(crosses(person)).to_have_count(0)
    assert page_errors == []


def test_only_the_declarer_has_abkuerzen_in_the_menu_beside_aufgeben_and_the_strip_holds_no_table_key(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE)

    declarer = table.pages[table.declarer_seat]
    for row in (SHORTEN, GIVE_UP):
        expect(button_of(declarer, row)).to_have_count(0)
        expect(menu_button(declarer, row)).to_be_visible()
        close_table_menu(declarer)
    for person in (*(table.pages[seat] for seat in opponents(table)), table.watcher):
        expect(menu_button(person, SHORTEN)).to_have_count(0)
    assert page_errors == []


def test_no_key_while_the_declarer_still_declares_or_a_chair_is_open_or_a_request_stands(
    deal_a_declaring_table: Callable[..., DeclaringTable], deal_a_game: Callable[..., PlayingTable]
) -> None:
    declaring = deal_a_declaring_table(PHONE)
    expect(menu_button(declaring.declarer, SHORTEN)).to_have_count(0)

    table = deal_a_game(PHONE)
    standing = opponents(table)[0]
    table.stand_up_through_the_api(standing)

    declarer = table.pages[table.declarer_seat]
    expect(menu_button(declarer, SHORTEN)).to_have_count(0)
    expect(menu_button(declarer, GIVE_UP)).to_have_count(0)


def test_a_shortening_with_a_demanded_level_names_the_level_on_every_page(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    # The table deals a random hand; before the first card no completed trick has put the level out of reach.
    table = deal_a_game(PHONE)

    table.declaring.step(table.declarer_seat, TABLE_SHORTEN_SUFFIX, claim="schneider")

    for person in table.everyone:
        expect(person.get_by_text(DEMANDS_SCHNEIDER, exact=True)).to_be_visible()
    assert page_errors == []


def test_a_tap_that_the_table_refuses_shows_the_failure_note_and_offers_the_key_again(
    deal_a_game: Callable[..., PlayingTable],
) -> None:
    # The browser logs the refused shortening as a console error; that refusal is the point of this test.
    table = deal_a_game(PHONE, console=False)
    declarer = table.pages[table.declarer_seat]

    expect_a_refused_tap_to_show_the_failure_note(
        declarer, f"{table.declaring.api_path}{TABLE_SHORTEN_SUFFIX}", lambda: tap_the_shorten_row(declarer)
    )
    expect(menu_button(declarer, SHORTEN)).to_be_enabled()
    expect(declarer.locator(REQUEST)).to_have_count(0)
