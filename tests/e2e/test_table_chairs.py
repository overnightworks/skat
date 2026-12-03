"""A look that draws the whole table tells each chair by role and name, and says a seat sentence once."""

from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.calling import AGENT_ADDERS_GROUP
from skat.web.mcp import SIT_DOWN_TOOL
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import answer_of, dealt_table
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.hands import PlayingTable, deal_playing_table
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.page_states import announcement
from tests.e2e.support.people import DESKTOP, McpAgent
from tests.e2e.support.tables import (
    call_through_the_api,
    open_new_table,
    plate_of,
    sit_in,
    sit_through_the_api,
    table_id_of,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

TABLE = text(SOURCE_LANGUAGE, "table.landmark")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")
FREE_CHAIR = text(SOURCE_LANGUAGE, "table.chairFree")
AGENT = text(SOURCE_LANGUAGE, "table.chairAgent")
AWAY = text(SOURCE_LANGUAGE, "table.seatAway")
DEALER = text(SOURCE_LANGUAGE, "table.dealer")
PLAYS = text(SOURCE_LANGUAGE, "table.plays")
DEFENDS = text(SOURCE_LANGUAGE, "table.defends")
ON_TURN = text(SOURCE_LANGUAGE, "table.chairOnTurn")
FOREHAND = text(SOURCE_LANGUAGE, "game.forehand")
MIDDLEHAND = text(SOURCE_LANGUAGE, "game.middlehand")
REARHAND = text(SOURCE_LANGUAGE, "game.rearhand")
SIT_QUESTION = text(SOURCE_LANGUAGE, "table.sitQuestion")
CANCEL = text(SOURCE_LANGUAGE, "table.sitQuestionCancel")
SIT_DOWN = text(SOURCE_LANGUAGE, "table.sitDown")
SEAT_FREE = text(SOURCE_LANGUAGE, "table.seatFree")
AGENT_SEAT = 3
KEPT_DAYS = 30
INVITATION_WITHIN_SECONDS = 15


def cards(count: int) -> str:
    return text(SOURCE_LANGUAGE, "table.chairCards", count=count)


def role_at(table: PlayingTable, seat: int) -> str:
    return PLAYS if seat == table.declarer_seat else DEFENDS


def keeps(days: int) -> str:
    return text(SOURCE_LANGUAGE, "table.chairKeeps", count=days)


def chair(person: Page, *facts: str) -> Locator:
    """The chair whose whole name is these facts in their order."""
    return person.get_by_role("main", name=TABLE).get_by_role("group", name=", ".join(facts), exact=True)


def open_at(open_person: Callable[..., Page], page_errors: list[str], address: str, username: str) -> Page:
    """A page of this person at the table's address, on the look the test runs on."""
    person = record_page_errors(open_person(username=username, **DESKTOP), page_errors)
    person.goto(address)
    expect(person.get_by_role("main", name=TABLE).get_by_role("group")).to_have_count(3)
    return person


def test_each_chair_tells_whether_the_viewer_a_person_an_agent_or_nobody_sits_there_and_who_is_away(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    anna = record_page_errors(open_person(username="anna", **DESKTOP), page_errors)
    path = open_new_table(anna, e2e_server)
    agent = McpAgent(e2e_server, "agent-subject-mozart-on-a-chair")
    agent.request("tools/list")
    sat_failed, _ = agent.call(SIT_DOWN_TOOL, table_id=table_id_of(path), seat=AGENT_SEAT, command_id="chairs-sit-0001")
    assert not sat_failed
    chairs = anna.request.get(f"{e2e_server.base_url}{TABLES_PATH}/{table_id_of(path)}").json()["chairs"]
    agent_name = chairs[AGENT_SEAT - 1]["occupant_name"]

    watcher = open_at(open_person, page_errors, anna.url, "dora")

    expect(chair(watcher, "anna")).to_be_visible()
    expect(chair(watcher, FREE_CHAIR)).to_be_visible()
    expect(chair(watcher, agent_name, AGENT)).to_be_visible()

    own = open_at(open_person, page_errors, anna.url, "anna")

    expect(chair(own, YOU)).to_be_visible()
    expect(chair(own, "anna")).to_have_count(0)

    own.close()
    anna.close()

    expect(chair(watcher, "anna", AWAY)).to_be_visible()
    expect(chair(watcher, "anna")).to_have_count(0)


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_an_agent_that_named_its_keep_period_at_its_accept_shows_it_beside_the_ai_mark_and_in_the_chairs_name(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> None:
    felix = record_page_errors(open_person(username="felix", groups=(AGENT_ADDERS_GROUP,), **DESKTOP), page_errors)
    path = open_new_table(felix, e2e_server)
    agent = ListeningAgent(e2e_server, member_of(felix).account.id, "Nova", "agent-subject-nova-keeps")
    watcher = open_at(open_person, page_errors, felix.url, "dora")
    try:
        call_through_the_api(felix, e2e_server, path, "Nova", INVITATION_WITHIN_SECONDS)
        agent.accept(agent.invitation_within(felix, INVITATION_WITHIN_SECONDS), keep_days=KEPT_DAYS)

        for person in (felix, watcher):
            nova = chair(person, "Nova", AGENT, keeps(KEPT_DAYS))
            expect(nova).to_be_visible()
            expect(nova).to_contain_text(keeps(KEPT_DAYS))
        expect(chair(watcher, "felix")).to_be_visible()
    finally:
        agent.close()


def test_in_the_auction_each_chair_tells_its_position_the_dealer_the_cards_left_and_whose_turn_it_is(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, DESKTOP)
    names = {
        seated["hand"]["position"]: seated["occupant_name"] for seated in answer_of(table.watcher, table)["chairs"]
    }

    expect(chair(table.watcher, names["forehand"], FOREHAND, cards(10))).to_be_visible()
    expect(chair(table.watcher, names["middlehand"], MIDDLEHAND, cards(10), ON_TURN)).to_be_visible()
    expect(chair(table.watcher, names["rearhand"], REARHAND, DEALER, cards(10))).to_be_visible()


def test_in_the_play_the_turn_and_the_cards_left_follow_each_card(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, DESKTOP)
    forehand, middlehand = (table.names[table.seat_at[position]] for position in ("forehand", "middlehand"))

    forehand_role = role_at(table, table.seat_at["forehand"])
    middlehand_role = role_at(table, table.seat_at["middlehand"])

    expect(chair(table.watcher, forehand, FOREHAND, forehand_role, cards(10), ON_TURN)).to_be_visible()
    expect(chair(table.watcher, middlehand, MIDDLEHAND, middlehand_role, cards(10))).to_be_visible()

    table.play_out(1)

    expect(chair(table.watcher, forehand, FOREHAND, forehand_role, cards(9))).to_be_visible()
    expect(chair(table.watcher, middlehand, MIDDLEHAND, middlehand_role, cards(10), ON_TURN)).to_be_visible()


def test_the_page_says_once_who_left_a_chair_and_who_plays_on(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, DESKTOP)
    leaver_seat = table.seat_at["rearhand"]
    viewer = open_at(open_person, page_errors, table.watcher.url, "erik")
    said = announcement(viewer)
    expect(said).to_have_count(1)
    expect(said).to_be_empty()

    table.stand_up_through_the_api(leaver_seat)

    expect(said).to_have_text(text(SOURCE_LANGUAGE, "table.standUpNotice", name=table.names[leaver_seat]))
    expect(said).to_have_count(1)
    freed = chair(viewer, FREE_CHAIR, REARHAND, DEALER, role_at(table, leaver_seat), cards(10))
    expect(freed).to_be_visible()

    sit_through_the_api(table.watcher, e2e_server, urlsplit(table.watcher.url).path, leaver_seat)

    expect(freed).to_have_count(0)
    sitter = table.view(table.seat_at["forehand"])["chairs"][leaver_seat - 1]["occupant_name"]
    expect(said).to_have_text(text(SOURCE_LANGUAGE, "table.playsOn", name=sitter))
    expect(said).to_have_count(1)


def test_a_tap_on_the_free_chair_of_a_running_hand_asks_first_the_no_leaves_it_free_and_the_yes_sits(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, DESKTOP)
    seat = table.seat_at["rearhand"]
    table.stand_up_through_the_api(seat)
    watcher = table.watcher
    question = watcher.get_by_role("dialog", name=SIT_QUESTION)

    sit_in(watcher, seat)

    expect(question).to_be_visible()

    question.get_by_role("button", name=CANCEL).click()

    expect(question).to_have_count(0)
    expect(plate_of(watcher, seat)).to_have_text(SEAT_FREE)

    sit_in(watcher, seat)
    question.get_by_role("button", name=SIT_DOWN).click()

    expect(plate_of(watcher, seat)).to_have_text(YOU)
    expect(question).to_have_count(0)
