from typing import TYPE_CHECKING, ClassVar

from skat.engine.bidding import VALID_BIDS
from skat.engine.kontra import Word
from skat.web.kontra import TABLE_KONTRA_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.call_frame import assert_page_fits_its_width
from tests.e2e.support.declaring import AuctionCall, DeclaringTable, bids, command_numbers, holds, passes
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.tables import open_table_with_options

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

KONTRA_OPTIONS = {"sayer": "any-opponent", "reach": "kontra-re", "deadline": "own-card"}
# Only an opponent who bid says Kontra, and the declarer answers with Re.
BIDDERS_ONLY_OPTIONS = {"sayer": "bidders-only", "reach": "kontra-re", "deadline": "own-card"}
FIRST_CARD_OPTIONS = {**BIDDERS_ONLY_OPTIONS, "deadline": "first-card"}
KEY = old_surface.KONTRA_KEY
STAMP = old_surface.CALLOUT


class KontraTable(DeclaringTable):
    """A table opened through the API with Kontra and Re under `kontra_options`."""

    kontra_options: ClassVar[dict[str, str]] = BIDDERS_ONLY_OPTIONS

    def _open_table(
        self, opener: Page, server: RunningServer, member_of: Callable[[Page], SeededMember], *, running_points: bool
    ) -> str:
        assert not running_points
        return open_table_with_options(
            opener, server, RawSession(server, member_of(opener)), {"kontra": self.kontra_options}
        )


class ContestedTable(KontraTable):
    """The forehand holds at the first bid and drops out at the second; the rearhand passes at once."""

    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        holds("forehand"),
        bids("middlehand", VALID_BIDS[-1]),
        passes("forehand"),
        passes("rearhand"),
    )


class LeadingTable(KontraTable):
    """The forehand outbids the middlehand, so the declarer leads and the middlehand may say Kontra."""

    declarer_position = "forehand"
    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        holds("forehand"),
        passes("middlehand"),
        passes("rearhand"),
    )


class FirstCardTable(ContestedTable):
    """The forehand bid and leads; the first card waits for its word."""

    kontra_options: ClassVar[dict[str, str]] = FIRST_CARD_OPTIONS


class LeadingFirstCardTable(LeadingTable):
    """The declarer leads; the first card waits for the middlehand's word."""

    kontra_options: ClassVar[dict[str, str]] = FIRST_CARD_OPTIONS


# The stamp leaves the felt by itself, so the parts are listed and measured in one page evaluation: a part cannot
# detach between the list and its measure.
MEASURE_PARTS = """selector => [...document.querySelectorAll(selector)].map(part => {
    if (part.getClientRects().length === 0) return null
    const { x, width } = part.getBoundingClientRect()
    return { x, width }
})"""


def expect_nothing_to_overflow(person: Page) -> None:
    assert_page_fits_its_width(person)
    viewport = person.viewport_size
    assert viewport is not None
    parts = on_its_look(person, Family.KONTRA, {Look.TODAY: old_surface.KONTRA_KEY_CALLOUT_AND_KEYS})
    for box in person.evaluate(MEASURE_PARTS, parts):
        assert box is not None
        assert box["x"] >= 0, box
        assert box["x"] + box["width"] <= viewport["width"], box


def say_kontra_as_an_opponent(table: PlayingTable) -> None:
    seat = table.seat_at["forehand"]
    view = table.view(seat)
    assert view["hand"]["playing"]["kontra"]["my_word"] == Word.KONTRA
    body = {
        "command_id": f"kontra-result-word-{next(command_numbers):04d}",
        "version": view["version"],
        "word": "kontra",
    }
    table.declaring.sessions[seat].post(f"{table.declaring.api_path}{TABLE_KONTRA_SUFFIX}", body)
    assert table.playing()["kontra"]["factor"] == Word.KONTRA.factor


def decline_of(word: str) -> str:
    return text(SOURCE_LANGUAGE, "kontra.decline", word=word)
