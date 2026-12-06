import re
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.deal import count_tags_of, skat_cards_of
from tests.e2e.support.hands import felt_faces
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.ramsch_stage import (
    BIDDING,
    RamschStageTable,
    deal,
    factor,
    push_bubbles_of,
    pushes,
    ramsch_plaque_of,
)
from tests.e2e.support.table_menu import close_table_menu, menu_button
from tests.e2e.support.tables import turn_chair_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

RAMSCH = text(SOURCE_LANGUAGE, "table.ramsch")
PLAYS = text(SOURCE_LANGUAGE, "table.plays")
PLAY_OPEN = text(SOURCE_LANGUAGE, "table.playOpen")
SHORTEN = text(SOURCE_LANGUAGE, "table.shorten")
PUSH_WORD = text(SOURCE_LANGUAGE, "table.push")
WAITING_FOR_PLAYERS = text(SOURCE_LANGUAGE, "table.waitingForPlayers")
CARDS_AFTER_A_TAKE = 12
ANY_FACTOR = re.compile(text(SOURCE_LANGUAGE, "table.pushFactor", factor=r"\d"))


def expect_one_push_at_the_middlehand(table: RamschStageTable, person: Page) -> None:
    """The plaque counts one push with its doubling, and the middlehand's chair says the word."""
    plaque = ramsch_plaque_of(person)
    expect(plaque).to_contain_text(pushes(1))
    expect(plaque).to_contain_text(factor(2))
    expect(table.chair(person, "middlehand").get_by_text(PUSH_WORD)).to_be_visible()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_everyone_sees_who_acts_and_the_pushes_with_their_factor_and_a_reload_changes_nothing(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, form_factor)
    forehand = table.name_of("forehand")
    on_turn = table.pages[table.seat_of("forehand")]

    for person in table.everyone:
        plaque = ramsch_plaque_of(person)
        expect(plaque).to_contain_text(RAMSCH)
        expect(plaque).not_to_contain_text(BIDDING)
        expect(skat_cards_of(person)).to_have_count(2)
        expect(person.get_by_text(PLAYS, exact=True)).to_have_count(0)
        if person is not on_turn:
            expect(plaque).to_contain_text(text(SOURCE_LANGUAGE, "table.chooses", name=forehand))
    expect(ramsch_plaque_of(on_turn)).not_to_contain_text(text(SOURCE_LANGUAGE, "table.chooses", name=forehand))
    table.expect_the_turn_at("forehand")

    table.take("forehand")

    for person in table.everyone:
        if person is not on_turn:
            expect(ramsch_plaque_of(person)).to_contain_text(text(SOURCE_LANGUAGE, "table.discards", name=forehand))
            expect(count_tags_of(table.chair(person, "forehand"))).to_have_text(str(CARDS_AFTER_A_TAKE))
        expect(skat_cards_of(person)).to_have_count(0)

    table.put_back_two_cards_that_are_no_jack("forehand")
    table.push("middlehand")

    for person in table.everyone:
        expect_one_push_at_the_middlehand(table, person)
        expect(push_bubbles_of(person)).to_have_count(1)
        expect(skat_cards_of(person)).to_have_count(2)
    table.expect_the_turn_at("rearhand")
    for person in table.everyone:
        if person is not table.pages[table.seat_of("rearhand")]:
            expect(ramsch_plaque_of(person)).to_contain_text(
                text(SOURCE_LANGUAGE, "table.chooses", name=table.name_of("rearhand"))
            )

    table.reload_everyone()

    for person in table.everyone:
        expect_one_push_at_the_middlehand(table, person)
    table.expect_the_turn_at("rearhand")


def test_a_table_that_does_not_double_counts_the_pushes_without_a_factor(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE, rule="no-doubling")

    table.push("forehand")
    table.push("middlehand")

    for person in table.everyone:
        expect(ramsch_plaque_of(person)).to_contain_text(pushes(2))
        expect(ramsch_plaque_of(person)).not_to_contain_text(ANY_FACTOR)
        expect(push_bubbles_of(person)).to_have_count(2)


@pytest.mark.parametrize("form_factor", [WIDTHS[0], WIDTHS[2]])
def test_the_play_keeps_the_count_and_draws_the_trick_without_a_declarer(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, form_factor)
    table.push("forehand")
    table.push("middlehand")
    table.take("rearhand")
    table.put_back_two_cards_that_are_no_jack("rearhand")

    for person in table.everyone:
        plaque = ramsch_plaque_of(person)
        expect(plaque).to_contain_text(pushes(2))
        expect(plaque).to_contain_text(factor(4))
        expect(plaque).not_to_contain_text(BIDDING)
        expect(push_bubbles_of(person)).to_have_count(0)
        expect(skat_cards_of(person)).to_have_count(0)
    table.expect_the_turn_at("forehand")

    table.lead_a_card("forehand")

    for person in table.everyone:
        expect(felt_faces(person)).to_have_count(1)
        expect(person.get_by_text(PLAYS, exact=True)).to_have_count(0)
        expect(ramsch_plaque_of(person)).to_contain_text(pushes(2))
    table.expect_the_turn_at("middlehand")

    table.reload_everyone()

    for person in table.everyone:
        expect(ramsch_plaque_of(person)).to_contain_text(factor(4))
        expect(felt_faces(person)).to_have_count(1)
    table.expect_the_turn_at("middlehand")


def test_an_open_chair_makes_the_plaque_wait_and_leaves_nobody_on_turn(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE)
    left = table.seat_of("rearhand")
    still_seated = [person for seat, person in table.pages.items() if seat != left]

    table.stand_up("rearhand")

    for person in (*still_seated, table.watcher):
        plaque = ramsch_plaque_of(person)
        expect(plaque).to_contain_text(WAITING_FOR_PLAYERS)
        expect(plaque).not_to_contain_text(text(SOURCE_LANGUAGE, "table.chooses", name=table.name_of("forehand")))
        expect(turn_chair_of(person)).to_have_count(0)


def test_no_row_to_play_open_or_to_shorten_in_a_ramsch(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal(open_person, e2e_server, member_of, page_errors, PHONE)

    table.play_the_first_card_after_two_pushes()

    for person in table.everyone:
        expect(felt_faces(person)).to_have_count(1)
        expect(menu_button(person, PLAY_OPEN)).to_have_count(0)
        expect(menu_button(person, SHORTEN)).to_have_count(0)
        close_table_menu(person)
    assert page_errors == []
