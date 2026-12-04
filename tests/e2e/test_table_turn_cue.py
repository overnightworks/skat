import json
from typing import TYPE_CHECKING

import pytest

from tests.e2e.support.audio import (
    VOICES_OF_ONE_CARD,
    tap,
    voices_started,
    wait_for_the_audio_unlocked,
    wait_for_voices_started,
)
from tests.e2e.support.browser import hide_the_tab
from tests.e2e.support.declaring import reload_and_wait
from tests.e2e.support.tables import expect_the_own_chair_off_turn, expect_the_turn_at_the_own_chair
from tests.e2e.support.turn_key import SETTINGS_KEY

if TYPE_CHECKING:
    from playwright.sync_api import Page

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

# The default sound set's „Du bist dran“ is six tones.
VOICES_OF_THE_TURN = 6
BUZZ = [40]
RECORD_BUZZES = "window.buzzes = []; navigator.vibrate = (pattern) => { window.buzzes.push(pattern); return true; };"


def second_to_play(table: PlayingTable) -> Page:
    """The page of the seat that is on turn after the forehand's card."""
    return table.pages[table.seat_at["middlehand"]]


def wait_for_buzzes(page: Page, count: int) -> None:
    page.wait_for_function("count => window.buzzes.length >= count", arg=count)


def keep_settings_and_reload(page: Page, settings: dict[str, object]) -> None:
    page.evaluate("([key, value]) => localStorage.setItem(key, value)", [SETTINGS_KEY, json.dumps(settings)])
    page.add_init_script(RECORD_BUZZES)
    reload_and_wait(page)


def test_the_turn_sounds_once_when_the_table_shows_it_and_not_again_for_the_moves_after_it(table: PlayingTable) -> None:
    second = second_to_play(table)
    tap(second)
    wait_for_the_audio_unlocked(second)
    before = len(voices_started(second))

    table.play_through_the_api(table.own_cards(table.seat_at["forehand"])[0])

    expect_the_turn_at_the_own_chair(second)
    wait_for_voices_started(second, before + VOICES_OF_THE_TURN)
    # The card another seat laid sounds beside the turn.
    assert sorted(voice["kind"] for voice in voices_started(second)[before:]) == ["noise", "noise", *["tone"] * 7]

    after_the_turn = len(voices_started(second))
    table.play_through_the_api(sorted(table.legal_cards(table.seat_at["middlehand"]))[0])
    expect_the_own_chair_off_turn(second)
    wait_for_voices_started(second, after_the_turn + VOICES_OF_ONE_CARD)
    # Only the player's own card sounds now; the turn has gone on to the next seat.
    assert len(voices_started(second)) == after_the_turn + VOICES_OF_ONE_CARD


def test_a_page_opened_on_the_turn_does_not_sound_it(table: PlayingTable) -> None:
    second = second_to_play(table)
    table.play_through_the_api(table.own_cards(table.seat_at["forehand"])[0])
    expect_the_turn_at_the_own_chair(second)

    second.reload()
    expect_the_turn_at_the_own_chair(second)
    tap(second)

    assert voices_started(second) == []


@pytest.mark.parametrize(("in_background", "voices"), [(False, 0), (True, VOICES_OF_THE_TURN)])
def test_a_hidden_tab_hears_the_turn_only_when_the_player_asked_for_it(
    table: PlayingTable, in_background: bool, voices: int
) -> None:
    second = second_to_play(table)
    keep_settings_and_reload(second, {"turnInBackground": in_background, "vibration": True})
    tap(second)
    hide_the_tab(second, hidden=True)

    table.play_through_the_api(table.own_cards(table.seat_at["forehand"])[0])

    # A hidden window hears the turn alone: the card another seat laid is not wanted there. The turn sounds and
    # vibrates in one step, so the buzz shows that the sound has had its say.
    expect_the_turn_at_the_own_chair(second)
    wait_for_buzzes(second, 1)
    if voices:
        wait_for_voices_started(second, voices)
    assert len(voices_started(second)) == voices


@pytest.mark.parametrize(("vibration", "buzzes"), [(False, []), (True, [BUZZ])])
def test_the_turn_vibrates_only_when_the_player_switched_it_on(
    table: PlayingTable, vibration: bool, buzzes: list[list[int]]
) -> None:
    second = second_to_play(table)
    keep_settings_and_reload(second, {"vibration": vibration})
    tap(second)
    wait_for_the_audio_unlocked(second)

    table.play_through_the_api(table.own_cards(table.seat_at["forehand"])[0])

    expect_the_turn_at_the_own_chair(second)
    # The turn vibrates in the step that sounds it, so its voices started show that the page has decided.
    wait_for_voices_started(second, VOICES_OF_ONE_CARD + VOICES_OF_THE_TURN)
    assert second.evaluate("window.buzzes") == buzzes
