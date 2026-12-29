from typing import TYPE_CHECKING

from design.words import text

from skat.web.words import SOURCE_LANGUAGE

if TYPE_CHECKING:
    from playwright.sync_api import Locator


def kit_text(key: str, *, count: int | None = None, **gaps: str) -> str:
    """The kit's text for `key` in the language Skat's pages are served in."""
    return text(SOURCE_LANGUAGE, key, count=count, **gaps)


def kit_ai_mark(within: Locator) -> Locator:
    """The kit's AI mark inside `within`, matched as a whole element so a name that holds the word is not it."""
    return within.get_by_text(kit_text("aiMark.label"), exact=True)
