from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, Response, expect

from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.tables import open_new_table, sit_in, watch, watchers_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

WAITING_FOR_PLAYERS = text(SOURCE_LANGUAGE, "table.waitingForPlayers")
BIDDING = text(SOURCE_LANGUAGE, "table.bidding")
CARDS_IN_A_HAND = 10
SUITS = ("kreuz", "pik", "herz", "karo")
DISPLAY_ORDER = [(suit, "jack") for suit in SUITS] + [
    (suit, rank) for suit in SUITS for rank in ("ace", "ten", "king", "queen", "nine", "eight", "seven")
]


def drawn_cards_of(person: Page) -> list[tuple[str, str]]:
    drawn = old_surface.card_faces(person).evaluate_all(
        "(faces) => faces.map((face) => [face.dataset.suit, face.dataset.rank])"
    )
    return [(suit, rank) for suit, rank in drawn]


def answer_cards_in_display_order(answer: dict[str, Any]) -> list[tuple[str, str]]:
    held = {(card["suit"], card["rank"]) for card in answer["hand"]["own_cards"]}
    return [card for card in DISPLAY_ORDER if card in held]


def is_table_answer(response: Response, table_path: str) -> bool:
    return response.url.endswith(table_path) and response.request.method == "GET"


def reload_and_read_the_answer(person: Page, table_path: str) -> dict[str, Any]:
    with person.expect_response(lambda response: is_table_answer(response, table_path)) as answer:
        person.reload()
    return answer.value.json()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_each_seated_player_sees_their_own_ten_cards_after_the_deal_and_a_reload(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    opener = record_page_errors(open_person(username="anna", **form_factor), page_errors)
    path = open_new_table(opener, e2e_server)
    second = record_page_errors(open_person(username="ben", **form_factor), page_errors)
    watch(second, e2e_server, path)
    sit_in(second, 2)
    third = record_page_errors(open_person(username="cleo", **form_factor), page_errors)
    watch(third, e2e_server, path)
    table_path = f"{TABLES_PATH}/{path.rsplit('/', 1)[-1]}"
    players = (opener, second, third)

    for person in (opener, second):
        expect(person.get_by_text(WAITING_FOR_PLAYERS, exact=True)).to_be_visible()
        expect(old_surface.card_faces(person)).to_have_count(0)

    sit_in(third, 3)

    for person in players:
        expect(old_surface.card_faces(person)).to_have_count(CARDS_IN_A_HAND)
        expect(old_surface.counter_word(person)).to_have_text(BIDDING)
    for person in players:
        cards_before_the_reload = drawn_cards_of(person)

        answer = reload_and_read_the_answer(person, table_path)

        expect(old_surface.card_faces(person)).to_have_count(CARDS_IN_A_HAND)
        assert cards_before_the_reload == answer_cards_in_display_order(answer)
        assert drawn_cards_of(person) == cards_before_the_reload


def test_a_watcher_sees_no_card_and_a_stream_message_leaves_a_players_hand_as_it_is(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    opener = record_page_errors(open_person(username="anna", **DESKTOP), page_errors)
    path = open_new_table(opener, e2e_server)
    for seat, username in ((2, "ben"), (3, "cleo")):
        sitter = record_page_errors(open_person(username=username, **DESKTOP), page_errors)
        watch(sitter, e2e_server, path)
        sit_in(sitter, seat)
    expect(old_surface.card_faces(opener)).to_have_count(CARDS_IN_A_HAND)
    cards_before_the_message = drawn_cards_of(opener)

    watcher = record_page_errors(open_person(username="dora", **DESKTOP), page_errors)
    watch(watcher, e2e_server, path)

    expect(watchers_of(watcher)).to_have_text("1")
    expect(watchers_of(opener)).to_have_text("1")
    expect(old_surface.counter_word(watcher)).to_have_text(BIDDING)
    expect(old_surface.card_faces(watcher)).to_have_count(0)
    assert drawn_cards_of(opener) == cards_before_the_message
