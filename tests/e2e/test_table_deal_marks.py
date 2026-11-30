from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect
from sqlalchemy import delete, update

from skat.store.schema import hand_cards, tables
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.table_menu import close_table_menu, menu_button
from tests.e2e.support.tables import chair_of, open_new_table, plate_of, sit_in, table_id_of, watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

STAND_UP = text(SOURCE_LANGUAGE, "table.standUp")
SEAT_AWAY = text(SOURCE_LANGUAGE, "table.seatAway")
DEALER = text(SOURCE_LANGUAGE, "table.dealer")
CARD_COUNT = text(SOURCE_LANGUAGE, "table.cardCount")
CARDS_IN_A_HAND = 10


@dataclass(frozen=True)
class Players:
    table_id: str
    anna: Page
    ben: Page
    cleo: Page
    watcher: Page


def expect_the_stand_up_row(person: Page) -> None:
    """The menu offers standing up; the menu is closed again, so that the table can be touched."""
    expect(menu_button(person, STAND_UP)).to_be_visible()
    close_table_menu(person)


def table_with_two_seated(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> Players:
    def person(username: str, **options: Any) -> Page:
        return record_page_errors(open_person(username=username, **form_factor), page_errors, **options)

    anna = person("anna")
    path = open_new_table(anna, server)
    ben = person("ben", console=False)
    watch(ben, server, path)
    sit_in(ben, 2)
    expect_the_stand_up_row(ben)
    cleo = person("cleo")
    watcher = person("dora")
    for looker in (cleo, watcher):
        watch(looker, server, path)
    return Players(table_id_of(path), anna, ben, cleo, watcher)


def deal_the_hand(players: Players) -> None:
    sit_in(players.cleo, 3)
    for person in (players.anna, players.ben, players.cleo, players.watcher):
        wait_for_the_hand(person)


def wait_for_the_hand(person: Page) -> None:
    expect(old_surface.skat_cards(person)).to_have_count(2)


def dealt_table(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> Players:
    players = table_with_two_seated(open_person, server, page_errors, form_factor)
    deal_the_hand(players)
    return players


def answer_of(person: Page, server: RunningServer, table_id: str) -> dict[str, Any]:
    return person.request.get(f"{server.base_url}{TABLES_PATH}/{table_id}").json()


def expect_the_hand_as_answered(person: Page, answer: dict[str, Any]) -> None:
    """The page shows the skat and, at each chair, what the server's answer tells the viewer that answer belongs to."""
    expect(old_surface.skat_cards(person)).to_have_count(answer["hand"]["skat_count"])
    for chair in answer["chairs"]:
        shown = chair_of(person, chair["seat"])
        position = text(SOURCE_LANGUAGE, f"game.{chair['hand']['position']}")
        expect(shown.get_by_text(position, exact=True)).to_have_count(1)
        is_dealer = chair["seat"] == answer["hand"]["dealer_seat"]
        expect(shown.get_by_title(DEALER, exact=True)).to_have_count(int(is_dealer))
        count = shown.get_by_title(CARD_COUNT, exact=True)
        if chair["is_mine"]:
            expect(count).to_have_count(0)
        else:
            expect(count).to_have_text(str(chair["hand"]["card_count"]))


def expect_nobody_away(person: Page) -> None:
    """A reloading player has no stream for a moment and shows away to the others; this waits until all are back."""
    expect(old_surface.chairs(person).filter(has_text=SEAT_AWAY)).to_have_count(0)


def expect_no_hand_shown(person: Page) -> None:
    expect(old_surface.skat_cards(person)).to_have_count(0)
    expect(old_surface.count_tags(person)).to_have_count(0)
    expect(old_surface.position_marks(person)).to_have_count(0)
    expect(person.get_by_title(DEALER, exact=True)).to_have_count(0)


def write_dealer(server: RunningServer, table_id: str, seat: int) -> None:
    with server.engine.begin() as connection:
        connection.execute(update(tables).where(tables.c.id == table_id).values(dealer=seat))


def end_the_hand(server: RunningServer, table_id: str) -> None:
    with server.engine.begin() as connection:
        connection.execute(delete(hand_cards).where(hand_cards.c.table_id == table_id))
        connection.execute(update(tables).where(tables.c.id == table_id).values(dealer=None, last_played_at=None))


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_every_viewer_sees_the_hand_as_the_server_answers_and_again_after_a_reload(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    players = dealt_table(open_person, e2e_server, page_errors, form_factor)

    for person, other_chairs in ((players.anna, 2), (players.watcher, 3)):
        answer = answer_of(person, e2e_server, players.table_id)
        expect_the_hand_as_answered(person, answer)
        expect(old_surface.count_tags(person)).to_have_text([str(CARDS_IN_A_HAND)] * other_chairs)
        expect_nobody_away(person)

        person.reload()
        wait_for_the_hand(person)

        expect_the_hand_as_answered(person, answer)
    assert answer_of(players.watcher, e2e_server, players.table_id)["hand"]["own_cards"] == []


def test_the_dealer_and_the_positions_follow_the_server_for_each_dealer(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    players = dealt_table(open_person, e2e_server, page_errors, DESKTOP)

    for dealer in (1, 2, 3):
        write_dealer(e2e_server, players.table_id, dealer)
        players.watcher.reload()
        wait_for_the_hand(players.watcher)

        answer = answer_of(players.watcher, e2e_server, players.table_id)
        assert answer["hand"]["dealer_seat"] == dealer
        expect_the_hand_as_answered(players.watcher, answer)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_stand_up_shows_before_during_and_after_a_hand_for_every_seated_player_and_never_for_a_watcher(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    players = table_with_two_seated(open_person, e2e_server, page_errors, form_factor)
    expect_the_stand_up_row(players.anna)
    for person in (players.anna, players.watcher):
        expect_no_hand_shown(person)

    deal_the_hand(players)

    expect_the_stand_up_row(players.anna)
    expect_the_stand_up_row(players.ben)
    expect(menu_button(players.watcher, STAND_UP)).to_have_count(0)
    close_table_menu(players.watcher)

    end_the_hand(e2e_server, players.table_id)
    players.ben.reload()

    expect_the_stand_up_row(players.ben)
    expect_no_hand_shown(players.ben)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_player_whose_stream_ends_shows_away_and_keeps_chair_and_cards(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    players = dealt_table(open_person, e2e_server, page_errors, form_factor)
    cleo_plate = plate_of(players.anna, 3)

    players.cleo.close()

    expect(cleo_plate).to_contain_text("cleo")
    expect(cleo_plate).to_contain_text(SEAT_AWAY)
    expect_the_hand_as_answered(players.anna, answer_of(players.anna, e2e_server, players.table_id))
