from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.kontra import FirstCardTable, LeadingFirstCardTable, decline_of
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.tables import turn_chair_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

KONTRA = text(SOURCE_LANGUAGE, "kontra.kontra")
RE = text(SOURCE_LANGUAGE, "kontra.re")
YOU = text(SOURCE_LANGUAGE, "kontra.you")


def owing_page(table: PlayingTable, position: str) -> Page:
    return table.pages[table.seat_at[position]]


def wait_line(person: Page, awaited: str = "") -> Locator:
    """The plaque's line that the first card waits on `awaited`; without a name, on anyone."""
    return person.get_by_text(text(SOURCE_LANGUAGE, "kontra.firstCardWaits", names=awaited).strip())


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_seat_owing_a_word_declines_it_and_every_other_page_reads_the_wait_from_the_line(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor, declaring=FirstCardTable)
    owing = owing_page(table, "forehand")
    others = [owing_page(table, "middlehand"), owing_page(table, "rearhand"), table.watcher]
    forehand_name = table.names[table.seat_at["forehand"]]

    expect(button_of(owing, KONTRA)).to_be_visible()
    expect(button_of(owing, decline_of(KONTRA))).to_be_visible()
    expect(wait_line(owing, YOU)).to_be_visible()
    for person in others:
        expect(wait_line(person, forehand_name)).to_be_visible()
        expect(turn_chair_of(person)).to_have_attribute("data-seat", str(table.seat_at["forehand"]))
        expect(button_of(person, decline_of(KONTRA))).to_have_count(0)

    button_of(owing, decline_of(KONTRA)).click()

    for person in table.everyone:
        expect(wait_line(person)).to_have_count(0)
    table.play_through_the_api(sorted(table.legal_cards(table.seat_at["forehand"]))[0])
    assert table.turn_seat() != table.seat_at["forehand"]
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_after_a_kontra_the_wait_moves_to_the_declarer_who_answers_with_re_or_declines(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor, declaring=FirstCardTable)
    declarer = table.pages[table.declarer_seat]
    declarer_name = table.names[table.declarer_seat]

    button_of(owing_page(table, "forehand"), KONTRA).click()

    expect(button_of(declarer, RE)).to_be_visible()
    expect(button_of(declarer, decline_of(RE))).to_be_visible()
    expect(wait_line(declarer, YOU)).to_be_visible()
    for person in (owing_page(table, "forehand"), owing_page(table, "rearhand"), table.watcher):
        expect(wait_line(person, declarer_name)).to_be_visible()

    button_of(declarer, decline_of(RE)).click()

    for person in table.everyone:
        expect(wait_line(person)).to_have_count(0)
    assert page_errors == []


def declare_grand_ouvert_hand(table: LeadingFirstCardTable) -> None:
    table.declare_through_the_api(action="declare", game="grand", hand=True, ouvert=True, announcement="schwarz")


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_open_declarer_who_leads_waits_on_the_middlehand_until_the_word_is_declined(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = LeadingFirstCardTable(open_person, e2e_server, member_of, page_errors, form_factor)
    declare_grand_ouvert_hand(table)
    others = [*table.others, table.watcher]
    chair_at = {chair["hand"]["position"]: chair for chair in table.chairs()}
    middlehand = chair_at["middlehand"]["seat"]

    for person in others:
        expect(turn_chair_of(person)).to_have_attribute("data-seat", str(middlehand))
    for person in (table.people[chair_at["rearhand"]["seat"]], table.watcher):
        expect(wait_line(person, chair_at["middlehand"]["occupant_name"])).to_be_visible()

    button_of(table.people[middlehand], decline_of(KONTRA)).click()

    for person in others:
        expect(wait_line(person)).to_have_count(0)
        expect(turn_chair_of(person)).to_have_attribute("data-seat", str(table.declarer_seat))
    assert page_errors == []
