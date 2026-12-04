"""The people at the table throw emotes from the tray, and every page at the table, a watcher's too, tells, draws and
plays each within a second; a page that moves shows the throw fly.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.audio import SHOWN_WITHIN_MILLISECONDS, expect_played_by_every_page, ready_to_hear
from tests.e2e.support.people import DESKTOP, FORM_FACTORS
from tests.e2e.support.thrown import FLIES, drawn_throws, told
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

TRAY_KEY = text(SOURCE_LANGUAGE, "table.reactions")
TRAY = text(SOURCE_LANGUAGE, "table.reactionTray")
CHEERS = text(SOURCE_LANGUAGE, "table.reactionCheers")
FIRE = text(SOURCE_LANGUAGE, "table.reactionFire")
KNOCK = text(SOURCE_LANGUAGE, "table.reactionKnock")
# Every emote but a knock flies onto the felt; the page draws a knock on a way of its own, so each is a case.
EMOTES = [pytest.param(FIRE, id="flying"), pytest.param(KNOCK, id="knock")]


def throwing_tray(person: Page) -> bool:
    """Opens the tray for a throw and says whether its key opened it; a tray that already stands needs no tap."""
    tray = person.get_by_role("group", name=TRAY)
    opened_from_its_key = not tray.is_visible()
    if opened_from_its_key:
        person.get_by_role("button", name=TRAY_KEY, exact=True).click()
    expect(tray).to_be_visible()
    return opened_from_its_key


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
@pytest.mark.parametrize("emote", EMOTES)
def test_an_emote_from_the_tray_is_told_with_its_throwers_name_on_every_page_and_sounds_within_a_second(
    deal_a_game: Callable[..., PlayingTable], form_factor: dict[str, Any], emote: str
) -> None:
    table = deal_a_game(form_factor)
    thrower_seat = table.seat_at["forehand"]
    thrower = table.pages[thrower_seat]
    heard_before = ready_to_hear(table)

    opened_from_its_key = throwing_tray(thrower)
    thrower.get_by_role("button", name=emote).click()

    sentence = f"{table.names[thrower_seat]} {emote}"
    for person in table.everyone:
        expect(told(person, sentence)).to_have_count(1, timeout=SHOWN_WITHIN_MILLISECONDS)
    expect_played_by_every_page(heard_before)
    if opened_from_its_key:
        expect(thrower.get_by_role("group", name=TRAY)).to_be_hidden()


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_a_watchers_emote_is_told_on_every_page_without_a_name(
    deal_a_game: Callable[..., PlayingTable], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor)
    heard_before = ready_to_hear(table)

    throwing_tray(table.watcher)
    table.watcher.get_by_role("button", name=CHEERS).click()

    for person in table.everyone:
        expect(told(person, CHEERS)).to_have_count(1, timeout=SHOWN_WITHIN_MILLISECONDS)
    expect_played_by_every_page(heard_before)


def test_a_thrown_emote_is_drawn_on_every_page_and_flies_on_a_page_that_moves(
    deal_a_game: Callable[..., PlayingTable],
) -> None:
    table = deal_a_game(DESKTOP)
    thrower = table.pages[table.seat_at["forehand"]]
    moving = let_it_move(table.watcher)
    ready_to_hear(table)

    throwing_tray(thrower)
    thrower.get_by_role("button", name=FIRE).click()

    for person in table.everyone:
        expect(drawn_throws(person)).to_have_count(1, timeout=SHOWN_WITHIN_MILLISECONDS)
    moving.wait_for_function(FLIES, arg=drawn_throws(moving).element_handle())
