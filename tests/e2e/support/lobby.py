"""The start page's entries of tables, found by their title."""

from typing import TYPE_CHECKING

from skat.web.words import SOURCE_LANGUAGE, text

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

    from skat.web.words import Language


def title_of(owner: str, language: Language = SOURCE_LANGUAGE) -> str:
    return text(
        language, "lobby.titleSibilant" if owner.lower().endswith(("s", "ß", "x", "z")) else "lobby.title", name=owner
    )


def title_heading(scope: Page | Locator, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The heading of the public table `owner` opened; a private table's heading carries its lock's name too."""
    return scope.get_by_role("heading", name=title_of(owner, language), exact=True)


def own_entry(person: Page, owner: str) -> Locator:
    """The entry of the table `owner` opened among the person's own tables, which is the link that opens it.

    An account keeps the tables of every test that signed in as it, so a test names each opener as no other does.
    """
    name = text(SOURCE_LANGUAGE, "lobby.openTable", title=title_of(owner))
    return person.get_by_role("link", name=name, exact=True)


def open_card(person: Page, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The entry of the open table `owner` opened, which is no link."""
    return person.get_by_role("article").filter(has=title_heading(person, owner, language))


def sit_keys(scope: Page | Locator, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The keys that sit a person at the open table `owner` opened, one per free chair."""
    name = text(language, "lobby.sitAt", title=title_of(owner, language))
    return scope.get_by_role("button", name=name, exact=True)
