"""The start page's entries of tables, found by their title."""

from typing import TYPE_CHECKING

from skat.web.words import SOURCE_LANGUAGE, text

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Literal

    from playwright.sync_api import Locator, Page

    from skat.web.words import Language


type AriaRole = Literal["button", "heading", "link"]


def titles_of(owner: str, language: Language = SOURCE_LANGUAGE) -> tuple[str, ...]:
    """The titles the table `owner` opened may carry, one per form of the genitive; which form a name takes is the
    page's to decide, and only one of them is ever on it.
    """
    return tuple(
        text(language, "lobby.title", owner=text(language, genitive, name=owner))
        for genitive in ("table.possessive", "table.possessiveApostrophe")
    )


def _named_by_title(
    scope: Page | Locator,
    role: AriaRole,
    owner: str,
    language: Language,
    name_of: Callable[[str], str],
) -> Locator:
    first, second = (scope.get_by_role(role, name=name_of(title), exact=True) for title in titles_of(owner, language))
    return first.or_(second)


def title_heading(scope: Page | Locator, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The heading of the public table `owner` opened; a private table's heading carries its lock's name too."""
    return _named_by_title(scope, "heading", owner, language, lambda title: title)


def own_entry(person: Page, owner: str) -> Locator:
    """The entry of the table `owner` opened among the person's own tables, which is the link that opens it.

    An account keeps the tables of every test that signed in as it, so a test names each opener as no other does.
    """
    return _named_by_title(
        person, "link", owner, SOURCE_LANGUAGE, lambda title: text(SOURCE_LANGUAGE, "lobby.openTable", title=title)
    )


def open_card(person: Page, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The entry of the open table `owner` opened, which is no link."""
    return person.get_by_role("article").filter(has=title_heading(person, owner, language))


def sit_keys(scope: Page | Locator, owner: str, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The keys that sit a person at the open table `owner` opened, one per free chair."""
    return _named_by_title(scope, "button", owner, language, lambda title: text(language, "lobby.sitAt", title=title))
