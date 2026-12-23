"""How the render pass of each further language is driven: a person's way to a surface, and the pass itself."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, get_args

import pytest
from design.testing import STANDARD_SIZES, assert_render_pass

from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import LANGUAGES, SOURCE_LANGUAGE, WORDS, Key
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.tables import expect_the_table_shown

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from design.testing import Size
    from playwright.sync_api import Page

    from skat.web.words import Language
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

FURTHER_LANGUAGES: list[Language] = [language for language in LANGUAGES if language != SOURCE_LANGUAGE]
SIZES = [pytest.param(size, id=f"{size['width']}x{size['height']}") for size in STANDARD_SIZES]
CATALOG_KEYS: tuple[str, ...] = get_args(Key.__value__)
# The elements that carry what a player typed, or its initial: the game line naming the declarer to an opponent,
# another person's lobby nameplate and tile, and the table's chairs, plates, marks and result.
USER_CONTENT = (".typed-name",)


@dataclass(frozen=True)
class Visit:
    """One person's way to a surface: in one language, at one size."""

    open_person: Callable[..., Page]
    open_in_language: Callable[..., Page]
    server: RunningServer
    member_of: Callable[[Page], SignedInMember]
    page_errors: list[str]
    language: Language
    size: Size

    @property
    def device(self) -> dict[str, Any]:
        return {"viewport": self.size}

    def open_signed_out(self, *, console: bool = True) -> Page:
        return record_page_errors(
            self.open_person(signed_in=False, locale=self.language, **self.device), self.page_errors, console=console
        )

    def open_signed_in(self, *, console: bool = True) -> Page:
        return record_page_errors(
            self.open_person(locale=self.language, **self.device), self.page_errors, console=console
        )

    def read_the_table(self, member: SignedInMember, table_id: str) -> Page:
        """The table as a member who sits at it reads it in the language, in a context of its own."""
        reader = self.open_in_language(member, self.language, self.device)
        reader.goto(f"{self.server.base_url}{TABLE_PAGE_PREFIX}{table_id}")
        expect_the_table_shown(reader)
        return reader


@dataclass(frozen=True)
class Allowances:
    """The boxes of a surface that may overflow, each with the reason it may: alone, or with everything inside them."""

    boxes: Mapping[str, str] = field(default_factory=dict[str, str])
    with_content: Mapping[str, str] = field(default_factory=dict[str, str])


def assert_render_pass_of_each_text(page: Page, language: Language, allowances: Allowances) -> None:
    assert_render_pass(
        page,
        language=language,
        keys=CATALOG_KEYS,
        words=WORDS,
        allow_overflow=allowances.boxes.keys(),
        allow_overflow_with_content=allowances.with_content.keys(),
        user_content=USER_CONTENT,
    )
