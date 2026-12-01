"""What the table page says of its own state: a lost line, a load that failed, a table that is not there.

Each reader keeps one name and signature for every look: it hands the page and the readers of its state, one per look
that draws it, to `looks.on_its_look`.
"""

from typing import TYPE_CHECKING

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from playwright.sync_api import Locator

    from tests.e2e.support.looks import Scope

NOT_FOUND = text(SOURCE_LANGUAGE, "closed.notFound")

_ANNOUNCEMENT = {Look.TODAY: old_surface.announcement, Look.LAMPE: lampe.announcement}
_STATUS_LINE = {Look.TODAY: old_surface.status_line, Look.LAMPE: lampe.status_line}
# The new look draws no alert, so it says a failed load once through the announcement.
_FAILED_LOAD = {Look.TODAY: old_surface.failed_load, Look.LAMPE: lampe.announcement}


def announcement(scope: Scope) -> Locator:
    """What the table says aloud, which is empty while it says nothing."""
    return on_its_look(scope, Family.PAGE_STATES, _ANNOUNCEMENT)(scope)


def said(scope: Scope, sentence: str) -> Locator:
    """The places where the page says `sentence` aloud, which count once however a look draws it for the eye."""
    return announcement(scope).filter(has_text=sentence)


def status_line(scope: Scope) -> Locator:
    """The line that says the page reconnects, or that too many pages are open; empty while the line stands."""
    return on_its_look(scope, Family.PAGE_STATES, _STATUS_LINE)(scope)


def failed_load(scope: Scope) -> Locator:
    """What the page says when the table could not be loaded."""
    return on_its_look(scope, Family.PAGE_STATES, _FAILED_LOAD)(scope)


def not_found_heading(scope: Scope) -> Locator:
    """The heading of a link whose table is gone, which both looks draw as a heading of this name."""
    return scope.get_by_role("heading", name=NOT_FOUND)
