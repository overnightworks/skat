"""What a rank of the standings shows beside its name, which both looks draw the same way."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Locator


def standing_place(row: Locator) -> Locator:
    return row.locator(".place")


def standing_total(row: Locator) -> Locator:
    return row.locator(".sum")


def standing_ai_mark(row: Locator) -> Locator:
    """The mark of an agent's seat in a rank's name: the design library's component, which no catalog key names."""
    return row.locator(".ai-mark")
