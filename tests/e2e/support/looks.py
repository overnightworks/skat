"""The look each page shows the table on, the regions a look draws, and the dispatch that reads a page on its own look.

A support helper that reads the table keeps one name and signature for every look: it hands the page and the readers
of its region, one per look that draws it, to `on_its_look`, which picks the page's own. A page's look is the one
`open_person` recorded for its browser context, never the look a test runs on, so a test may hold pages of both.
"""

from enum import StrEnum
from typing import TYPE_CHECKING
from weakref import WeakKeyDictionary

from playwright.sync_api import Locator, Page

if TYPE_CHECKING:
    from collections.abc import Mapping

    from playwright.sync_api import BrowserContext, FrameLocator

type Scope = Page | FrameLocator


class Look(StrEnum):
    """A surface a page shows the table on: today's, or a look that draws the whole table, named by its id."""

    TODAY = "today"
    LAMPE = "lampe"


class Family(StrEnum):
    """A region of the table surface: the part one slice draws on a look, with the readers that read it there.

    `OFF_TABLE` is drawn by no look: a module that needs it shows no table and runs once, without a look.
    """

    CHAIRS = "chairs"
    SEATS = "seats"
    AUCTION = "auction"
    DEAL = "deal"
    DECLARING = "declaring"
    HAND = "hand"
    TRICK = "trick"
    CARD_AHEAD = "card ahead"
    KONTRA = "Kontra and early ends"
    RESULT = "result"
    SERIES = "series"
    REACTIONS = "reactions"
    CALL = "call"
    FRAME = "frame"
    SETTINGS = "settings"
    AGENTS = "agents"
    PAGE_STATES = "page states"
    OFF_TABLE = "off-table"


class ResultLine(StrEnum):
    """A part of the result card a test reads, which each look names by a selector inside its card.

    A row's parts (`NAME`, `GAIN`, `GONE`) are selectors inside the row `ROW` names.
    """

    HEADING = "heading"
    VALUE = "value"
    DOUBLING = "doubling"
    EQUATION = "equation"
    LIST = "list line"
    GAME = "game line"
    SUB = "game line with its stamp"
    MISSED = "missed announcement"
    RAISE = "raise"
    STAMP = "stamp"
    STAMP_AUTHOR = "stamp author"
    DECIDING = "deciding trick card"
    SEAL = "seal on the deciding trick"
    CHIPS = "chips"
    EYES = "eyes"
    EYE_COUNTS = "eye counts"
    ROW = "seat row"
    NAME = "seat name"
    GAIN = "seat gain"
    GONE = "gone note"


class RegionNotDrawnError(AssertionError):
    """A helper read a page whose look does not draw the helper's region yet."""


_look_of_context: WeakKeyDictionary[BrowserContext, Look] = WeakKeyDictionary()


def show_on(context: BrowserContext, look: Look) -> None:
    """Every page of `context` shows the table on `look`."""
    _look_of_context[context] = look


def look_of(scope: Scope | Locator) -> Look:
    """The look `scope`'s page shows; a context nobody recorded runs no switch and shows today's surface."""
    if isinstance(scope, Page):
        page = scope
    elif isinstance(scope, Locator):
        page = scope.page
    else:
        page = scope.owner.page
    return _look_of_context.get(page.context, Look.TODAY)


def on_its_look[Reader](scope: Scope | Locator, region: Family, readers: Mapping[Look, Reader]) -> Reader:
    """The reader of `scope`'s own look among `readers`, which read a part of `region`.

    A look without a reader there does not draw the region yet, and the read fails naming it.
    """
    look = look_of(scope)
    if look not in readers:
        message = f"the look {look} does not draw the region {region.value!r} yet"
        raise RegionNotDrawnError(message)
    return readers[look]


def bid_chip_row(scope: Scope) -> Locator:
    """The row of bid chips, which both looks draw under one class."""
    return scope.locator(".bid-chips")
