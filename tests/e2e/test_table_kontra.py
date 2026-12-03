import json
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, Route, expect

from skat.web.kontra import TABLE_KONTRA_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of
from tests.e2e.support.kontra import ContestedTable, kontra_sayer, plaque_line, says_kontra, stamp
from tests.e2e.support.people import PHONE, WIDTHS

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable


pytestmark = pytest.mark.e2e

KONTRA = text(SOURCE_LANGUAGE, "kontra.kontra")
RE = text(SOURCE_LANGUAGE, "kontra.re")
COMMAND_FAILED = text(SOURCE_LANGUAGE, "kontra.commandFailed")


def passed_at_once(table: PlayingTable) -> Page:
    return table.pages[table.seat_at["rearhand"]]


def expect_every_page_to_show(table: PlayingTable, sayer: str, word: str, factor: int) -> None:
    for person in table.everyone:
        expect(stamp(person, sayer, word)).to_be_visible()
        expect(plaque_line(person, word, factor)).to_be_visible()


def expect_no_word_to_say(person: Page) -> None:
    for word in (KONTRA, RE):
        expect(button_of(person, word)).to_have_count(0)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_opponent_who_bid_says_kontra_and_the_declarer_re_and_every_page_shows_each_word_and_the_factor(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor, declaring=ContestedTable)
    declarer = table.pages[table.declarer_seat]
    expect(button_of(says_kontra(table), KONTRA)).to_be_visible()
    for person in (passed_at_once(table), declarer, table.watcher):
        expect_no_word_to_say(person)

    button_of(says_kontra(table), KONTRA).click()

    expect_every_page_to_show(table, kontra_sayer(table), KONTRA, 2)
    expect_no_word_to_say(says_kontra(table))
    expect(button_of(declarer, RE)).to_be_visible()
    expect_no_word_to_say(passed_at_once(table))

    button_of(declarer, RE).click()

    expect_every_page_to_show(table, table.names[table.declarer_seat], RE, 4)
    for person in table.everyone:
        expect_no_word_to_say(person)
    assert page_errors == []


def test_a_double_tap_sends_one_request(deal_a_game: Callable[..., PlayingTable], page_errors: list[str]) -> None:
    table = deal_a_game(PHONE, declaring=ContestedTable)
    saying = says_kontra(table)
    sent: list[str] = []
    saying.on(
        "request", lambda request: sent.append(request.url) if request.url.endswith(TABLE_KONTRA_SUFFIX) else None
    )

    button_of(saying, KONTRA).dblclick()

    expect(button_of(saying, KONTRA)).to_have_count(0)
    assert len(sent) == 1
    assert page_errors == []


def test_a_refused_word_shows_the_refusal_and_leaves_the_key_to_try_again_with_a_new_command_id(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    # The browser logs the refused word as a console error; that refusal is the point of this test.
    table = deal_a_game(PHONE, console=False, declaring=ContestedTable)
    saying = says_kontra(table)
    command_ids: list[str] = []

    def refuse_the_first(route: Route) -> None:
        command_ids.append(json.loads(route.request.post_data or "")["command_id"])
        if len(command_ids) == 1:
            route.fulfill(status=409, json={"reason": "stale-version"})
        else:
            route.continue_()

    saying.route(f"**{table.declaring.api_path}{TABLE_KONTRA_SUFFIX}", refuse_the_first)
    button_of(saying, KONTRA).click()

    expect(saying.get_by_role("status").filter(has_text=COMMAND_FAILED)).to_be_visible()
    button_of(saying, KONTRA).click()

    expect_every_page_to_show(table, kontra_sayer(table), KONTRA, 2)
    assert len(set(command_ids)) == 2
    assert page_errors == []


def test_the_key_takes_the_keyboard(deal_a_game: Callable[..., PlayingTable], page_errors: list[str]) -> None:
    table = deal_a_game(PHONE, declaring=ContestedTable)
    saying = says_kontra(table)

    button_of(saying, KONTRA).focus()
    saying.keyboard.press("Enter")

    expect_every_page_to_show(table, kontra_sayer(table), KONTRA, 2)
    assert page_errors == []
