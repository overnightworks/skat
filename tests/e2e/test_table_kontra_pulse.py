"""The pulse of the live Kontra and Re key on the new look „Unter der Lampe“: on a device that asks for less motion the
key stands still; while the page runs a motion set its halo pulses without end, in what a browser composes alone; while
its word is on the way it stands still again; and once the word is said it is gone.

The module runs on `lampe` alone, the one look whose key pulses.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Route, expect

from skat.web.kontra import TABLE_KONTRA_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of
from tests.e2e.support.kontra import ContestedTable, says_kontra
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

KONTRA = text(SOURCE_LANGUAGE, "kontra.kontra")
RE = text(SOURCE_LANGUAGE, "kontra.re")
# Each animation that plays on a key or on a layer the key draws itself: whether it runs without end, and the
# properties it changes.
PLAYING_ON_THE_KEY = """(key) => key.getAnimations({ subtree: true }).map((played) => ({
    endless: played.playState === "running" && played.effect.getComputedTiming().iterations === Infinity,
    changes: [...new Set(played.effect.getKeyframes().flatMap((frame) => Object.keys(frame)))]
        .filter((name) => !["offset", "computedOffset", "easing", "composite"].includes(name)),
}))"""
# What a browser moves without painting the key again; a motion without end changes nothing else.
COMPOSED = {"opacity", "transform"}


def expect_the_key_to_pulse(key: Locator) -> None:
    """The key can be tapped while a motion on it runs without end, and every such motion is composed alone."""
    expect(key).to_be_enabled()
    endless = [set(played["changes"]) for played in key.evaluate(PLAYING_ON_THE_KEY) if played["endless"]]
    assert endless
    assert all(changes <= COMPOSED for changes in endless)


def expect_the_key_to_stand_still(key: Locator) -> None:
    expect(key).to_be_visible()
    assert key.evaluate(PLAYING_ON_THE_KEY) == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_key_of_a_word_stands_still_until_the_page_moves_and_then_pulses_without_end_until_the_word_is_said(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_game(form_factor, declaring=ContestedTable)
    saying, declarer = says_kontra(table), let_it_move(table.pages[table.declarer_seat])
    expect_the_key_to_stand_still(button_of(saying, KONTRA))

    let_it_move(saying)

    for person, word in ((saying, KONTRA), (declarer, RE)):
        expect_the_key_to_pulse(button_of(person, word))
        button_of(person, word).click()
        expect(button_of(person, word)).to_have_count(0)
    assert page_errors == []


def test_a_key_whose_word_is_on_the_way_stands_still_until_the_word_is_said(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE, declaring=ContestedTable)
    saying = let_it_move(says_kontra(table))
    key = button_of(saying, KONTRA)
    the_word_sent = f"**{table.declaring.api_path}{TABLE_KONTRA_SUFFIX}"
    held: list[Route] = []
    saying.route(the_word_sent, lambda route: held.append(route))
    expect_the_key_to_pulse(key)

    with saying.expect_request(the_word_sent):
        key.click()

    expect(key).to_be_disabled()
    expect_the_key_to_stand_still(key)
    held[0].continue_()
    expect(key).to_have_count(0)
    assert page_errors == []
