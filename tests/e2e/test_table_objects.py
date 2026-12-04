"""The people at the table tap the objects of the table, and every page at the table, a watcher's too, plays each
within a second; Klassik has an ambience of its own that sounds only after a tap.
"""

from typing import TYPE_CHECKING, Any

import pytest

from skat.table.look_ids import DEFAULT_TABLE_STYLE
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.audio import (
    expect_played_by_every_page,
    ready_to_hear,
    sea_levels,
    sea_starts,
    tap,
    wait_for_the_sea_to_fall_silent,
    wait_for_the_sea_to_start,
)
from tests.e2e.support.people import DESKTOP, FORM_FACTORS
from tests.e2e.support.style import expect_the_style, give_the_table_its_style

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

SOUND_PANEL = text(SOURCE_LANGUAGE, "sound.panelName")
TONE = text(SOURCE_LANGUAGE, "sound.tone")
OBJECTS = [
    pytest.param("strandbar", "table.objectCocktail", id="cocktail"),
    pytest.param("strandbar", "table.objectShell", id="shell"),
    pytest.param(DEFAULT_TABLE_STYLE, "table.objectLamp", id="lamp"),
]


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
@pytest.mark.parametrize(("style", "object_word"), OBJECTS)
def test_a_tap_on_an_object_of_the_table_sounds_on_every_page(
    deal_a_game: Callable[..., PlayingTable], form_factor: dict[str, Any], style: str, object_word: str
) -> None:
    table = deal_a_game(form_factor)
    give_the_table_its_style(table.pages[table.seat_at["forehand"]], table.everyone, style)
    heard_before = ready_to_hear(table)

    table.watcher.get_by_role("button", name=text(SOURCE_LANGUAGE, object_word), exact=True).click()

    expect_played_by_every_page(heard_before)


def test_klassiks_ambience_starts_only_after_a_tap_and_follows_the_mute(
    deal_a_game: Callable[..., PlayingTable],
) -> None:
    table = deal_a_game(DESKTOP)
    watcher = table.watcher
    expect_the_style(watcher, DEFAULT_TABLE_STYLE)
    assert sea_starts(watcher) == 0

    tap(watcher)

    wait_for_the_sea_to_start(watcher)
    assert sea_levels(watcher)[-1] > 0
    watcher.get_by_role("button", name=SOUND_PANEL).click()
    watcher.get_by_role("switch", name=TONE).set_checked(False)
    wait_for_the_sea_to_fall_silent(watcher)
