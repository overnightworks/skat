import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from skat.web.words import SOURCE_LANGUAGE, WORDS
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.hands import PlayingTable, deal_playing_table
from tests.e2e.support.people import PHONE
from tests.e2e.support.tables import expect_the_table_shown

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

RECORDING_AUDIO_SCRIPT = Path(__file__).with_name("recording_audio.js")
# A card in the set a device starts with, „Stammtisch“, sounds as two noise bursts and one tone, and its voices start at
# the cue's time plus the engine's lead.
VOICES_OF_ONE_CARD = 3
# The recordings of the page's language, which the page decodes once its voice is on.
RECORDING_COUNT = sum(key.startswith("voice.") for key in WORDS[SOURCE_LANGUAGE])
# The file of a recording is named by its catalog key and a hash of its bytes, after a dot.
RECORDED_KEY = re.compile(r"/(voice\.\w+)\.[\w-]+\.mp3$")
# The confirmations the voice says for a hold instead of its number.
CONFIRMATIONS = {key for key in WORDS[SOURCE_LANGUAGE] if key.startswith("voice.hold")}


def voices_started(page: Page) -> list[dict[str, Any]]:
    """The voices the page started on the recording stand-in for Web Audio, in the order they started."""
    return page.evaluate("window.voicesStarted")


def wait_for_voices_started(
    page: Page, count: int, *, within_milliseconds: float | None = None, polling: float | None = None
) -> None:
    """Waits until the page has started `count` voices, for at most the time given."""
    page.wait_for_function(
        "count => window.voicesStarted.length >= count",
        arg=count,
        timeout=within_milliseconds,
        polling=polling,
    )


def wait_for_the_audio_unlocked(page: Page) -> None:
    """Waits until a tap has woken the page's audio, after which a cue the page plays starts voices at once."""
    page.wait_for_function("window.unlocks > 0")


def sea_starts(page: Page) -> int:
    """How often the page started its looped ambience, the sea."""
    return page.evaluate("window.seaStarts")


def sea_levels(page: Page) -> list[float]:
    """The levels the page set its looped ambience to, in order."""
    return page.evaluate("window.seaLevels")


def wait_for_the_sea_to_start(page: Page) -> None:
    page.wait_for_function("window.seaStarts > 0")


def wait_for_the_sea_to_fall_silent(page: Page) -> None:
    page.wait_for_function("window.seaLevels.at(-1) === 0")


def playing_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> PlayingTable:
    """Three people at a table in the play of a Kreuz game, a watcher beside them."""
    return deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, game="kreuz")


def open_at(open_person: Callable[..., Page], page_errors: list[str], table: PlayingTable, **context: Any) -> Page:
    """The table's watcher page, opened in the browser context the keywords describe."""
    watcher = record_page_errors(open_person(**context), page_errors)
    watcher.goto(table.watcher.url)
    expect_the_table_shown(watcher)
    return watcher


def open_watcher(
    open_person: Callable[..., Page], page_errors: list[str], table: PlayingTable, **form_factor: object
) -> Page:
    return open_at(open_person, page_errors, table, **PHONE, **form_factor)


def tap(page: Page) -> None:
    page.keyboard.press("Shift")


def recordings_started(page: Page) -> list[dict[str, Any]]:
    """The recordings the page played on the stand-in in the order they started, with the path each came from."""
    return page.evaluate("window.recordingsStarted")


def keys_said(page: Page) -> list[str]:
    """The catalog keys of the recordings the page played, in the order they started."""
    found = [RECORDED_KEY.search(recording["url"]) for recording in recordings_started(page)]
    return [match.group(1) for match in found if match is not None]


def wait_for_recordings_decoded(page: Page, count: int) -> None:
    """Waits until the page has decoded `count` recordings, which is when its voice can say any word at once."""
    page.wait_for_function("count => window.recordingsDecoded >= count", arg=count)


def wait_for_recordings_started(page: Page, count: int) -> None:
    page.wait_for_function("count => window.recordingsStarted.length >= count", arg=count)


# A reaction reaches every page and is played within this many milliseconds of the throw.
SHOWN_WITHIN_MILLISECONDS = 1000
_POLLING_MILLISECONDS = 100


def ready_to_hear(table: PlayingTable) -> dict[Page, int]:
    """A tap wakes the sound of every page; the voices each has started by now.

    The tap also fetches the voice's recordings, which a device that never chose the voice has on, so each page has
    decoded them before a reaction is timed against its second.
    """
    for person in table.everyone:
        tap(person)
    for person in table.everyone:
        wait_for_recordings_decoded(person, RECORDING_COUNT)
    return {person: len(voices_started(person)) for person in table.everyone}


def expect_played_by_every_page(heard_before: dict[Page, int]) -> None:
    for person, count in heard_before.items():
        wait_for_voices_started(
            person, count + 1, within_milliseconds=SHOWN_WITHIN_MILLISECONDS, polling=_POLLING_MILLISECONDS
        )
