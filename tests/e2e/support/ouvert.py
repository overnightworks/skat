"""What the tests read of a game declared ouvert: the open cards, the tag and the name the game is told by."""

import json
from typing import Any

from playwright.sync_api import Locator, Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import (
    CARDS_IN_A_HAND,
    OUVERT_RUNG,
    SCHNEIDER,
    SCHWARZ,
    DeclaringTable,
    button_of,
)
from tests.e2e.support.hands import faces_of, open_cards
from tests.e2e.support.tables import chair_of

OPEN_TAG = text(SOURCE_LANGUAGE, "table.open")
OPEN_FOR_ALL = text(SOURCE_LANGUAGE, "table.openForAll")
LEVELS = (SCHNEIDER, SCHWARZ, OUVERT_RUNG)


def declarer_chair(person: Page, table: DeclaringTable) -> Locator:
    return chair_of(person, table.declarer_seat)


def open_tag(person: Page) -> Locator:
    """The tag a player wears whose cards lie open for everyone else."""
    return person.get_by_title(OPEN_FOR_ALL, exact=True)


def expect_the_game_named(person: Page, name: str) -> None:
    """The page names the declared game by exactly this name, with no announcement beside it."""
    expect(person.get_by_text(name, exact=True)).to_be_visible()


def tap_keys(declarer: Page, *names: str) -> None:
    """The declarer taps the keys of these names, one after the other."""
    for name in names:
        button_of(declarer, name).click()


def expect_no_levels(declarer: Page) -> None:
    """The hand panel offers no level to announce, as for a Null game."""
    for level in LEVELS:
        expect(button_of(declarer, level)).to_have_count(0)


def the_view(table: DeclaringTable, seat: int) -> dict[str, Any]:
    return json.loads(table.sessions[seat].get(table.api_path))


def onlookers(table: DeclaringTable) -> list[Page]:
    return [*table.others, table.watcher]


def expect_open_cards_without_the_skat(table: DeclaringTable, skat: set[tuple[str, str]]) -> None:
    held = {(card["suit"], card["rank"]) for card in the_view(table, table.declarer_seat)["hand"]["own_cards"]}
    assert not held & skat
    for person in onlookers(table):
        chair = declarer_chair(person, table)
        expect(open_cards(chair)).to_have_count(CARDS_IN_A_HAND)
        assert faces_of(open_cards(chair)) == held
        assert not faces_of(person) & skat
    for seat in range(1, 4):
        if seat != table.declarer_seat:
            view = the_view(table, seat)["hand"]
            assert not {(c["suit"], c["rank"]) for c in view.get("open_cards", [])} & skat
            assert not {(c["suit"], c["rank"]) for c in view.get("own_cards", [])} & skat
