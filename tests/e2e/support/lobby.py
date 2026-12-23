"""The start page's entries of tables, found by their title."""

from typing import TYPE_CHECKING

from skat.web.words import SOURCE_LANGUAGE, text

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

    from skat.web.words import Language


def title_of(owner: str, language: Language = SOURCE_LANGUAGE) -> str:
    return text(language, "lobby.titleSibilant" if owner.endswith("s") else "lobby.title", name=owner)


def own_entry(person: Page, owner: str) -> Locator:
    """The entry of the table `owner` opened among the person's own tables, which is the link that opens it."""
    return person.get_by_role("link", name=text(SOURCE_LANGUAGE, "lobby.openTable", title=title_of(owner)))


def open_card(person: Page, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The entry of the open table `owner` opened, which is no link."""
    return person.get_by_role("article").filter(has=person.get_by_role("heading", name=title_of(owner, language)))
