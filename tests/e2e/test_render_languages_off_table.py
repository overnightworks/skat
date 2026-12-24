"""Skat in each further language: every page off the table passes design's render pass at each of its standard sizes."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import quote

import pytest
from design.words import text as kit_text
from playwright.sync_api import expect

from skat.web.constants import (
    AUTH_CALLBACK_PATH,
    AUTH_START_PATH,
    CALL_SIGN_IN_PATH,
    LOGIN_PATH,
    NO_ACCESS_PATH,
    RETURN_PATH_QUERY_NAME,
)
from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import pass_on
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.render_pass import (
    FURTHER_LANGUAGES,
    SIZES,
    Allowances,
    Visit,
    assert_render_pass_of_each_text,
)
from tests.e2e.support.tables import open_new_table, open_table_with_options, sit_in, watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from design.testing import Size
    from playwright.sync_api import Page

    from skat.web.words import Language
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

FORGED_CALLBACK = f"{AUTH_CALLBACK_PATH}?state=forged&code=x"
ROUTE_THAT_DOES_NOT_EXIST = "/no-such-page"
A_NAME_THAT_FILLS_ITS_PLATE = "bartholomaeus-reichenbach"
A_TYPED_NAME = "silas"
# Names of people in the lobby. A catalog text whose first letter is one too, so the initial on a lobby chair's tile
# needs the mark as the name does.
LOBBY_OPENER = text(SOURCE_LANGUAGE, "game.rankQueen")


def sign_in_page(path: str, status: int, action_key: str) -> Callable[[Visit], Page]:
    """A sign-in page as the server renders it, ready once its one action reads in the language."""

    def open_it(visit: Visit) -> Page:
        person = visit.open_signed_out(console=status == 200)
        response = person.goto(f"{visit.server.base_url}{path}")
        assert response is not None
        assert response.status == status
        expect(person).to_have_title(text(visit.language, "app.name"))
        action = kit_text(visit.language, action_key)
        expect(
            person.get_by_role("link", name=action, exact=True).or_(
                person.get_by_role("button", name=action, exact=True)
            )
        ).to_have_count(1)
        for key in ("legal.imprint", "legal.privacy", "legal.terms"):
            expect(person.get_by_role("link", name=text(visit.language, key))).to_have_count(1)
        return person

    return open_it


def hydrated_call_sign_in_page(visit: Visit) -> Page:
    table_path = f"{TABLE_PAGE_PREFIX}{'0' * 32}"
    person = visit.open_signed_out()
    person.goto(f"{visit.server.base_url}{CALL_SIGN_IN_PATH}?{RETURN_PATH_QUERY_NAME}={quote(table_path, safe='')}")
    # Only the page's script knows the table, so its sign-in address carries the return path once it has hydrated.
    expect(person.get_by_role("link", name=kit_text(visit.language, "signIn.logIn"), exact=True)).to_have_attribute(
        "href", f"{AUTH_START_PATH}?{RETURN_PATH_QUERY_NAME}={quote(table_path, safe='')}"
    )
    return person


def start_page_with_an_open_table(visit: Visit) -> Page:
    # Open tables, so the page shows the words of a lobby entry too: one opened under a name that the pass knows as a
    # catalog text, and one with a name that fills the nameplate of the row's last chair, so that plate hangs over the
    # row's edge.
    open_new_table(visit.open_person(username=LOBBY_OPENER), visit.server)
    opener = visit.open_person(username=A_TYPED_NAME)
    path = open_table_with_options(opener, visit.server, RawSession(visit.server, visit.member_of(opener)), {})
    sitter = visit.open_person(username=A_NAME_THAT_FILLS_ITS_PLATE)
    watch(sitter, visit.server, path)
    sit_in(sitter, 3)
    person = visit.open_signed_in()
    person.goto(f"{visit.server.base_url}/")
    expect(person.get_by_role("button", name=text(visit.language, "start.newTable"))).to_be_visible()
    for name in (LOBBY_OPENER, A_TYPED_NAME, A_NAME_THAT_FILLS_ITS_PLATE):
        expect(person.get_by_text(name, exact=True).first).to_be_attached()
    return person


def error_page(visit: Visit) -> Page:
    person = visit.open_signed_in(console=False)
    person.route(
        f"{visit.server.base_url}{ROUTE_THAT_DOES_NOT_EXIST}",
        lambda route: route.fulfill(response=pass_on(route, url=f"{visit.server.base_url}/")),
    )
    person.goto(f"{visit.server.base_url}{ROUTE_THAT_DOES_NOT_EXIST}")
    expect(person.get_by_text(text(visit.language, "app.pageNotFound"))).to_be_visible()
    return person


@dataclass(frozen=True)
class Surface:
    """A page that opens itself and awaits its own ready sign, and what of it may overflow."""

    open: Callable[[Visit], Page]
    allowances: Allowances = field(default_factory=Allowances)


THE_LOBBY_ALLOWANCES = Allowances(
    boxes={
        ".lobby-plate": "A seat's nameplate hangs over the seat's edges, and the outer seats' plates over the row's,"
        " into the card's padding.",
        ".lobby-badge": "The count of the waiting tables sits on the corner of the lobby key's round face.",
    }
)


SURFACES = [
    pytest.param(Surface(sign_in_page(LOGIN_PATH, 200, "signIn.logIn")), id="signed-out"),
    pytest.param(Surface(sign_in_page(CALL_SIGN_IN_PATH, 200, "signIn.logIn")), id="call"),
    pytest.param(Surface(sign_in_page(FORGED_CALLBACK, 403, "signIn.tryAgain")), id="login-failed"),
    pytest.param(Surface(sign_in_page(NO_ACCESS_PATH, 200, "signIn.logOut")), id="no-access"),
    pytest.param(Surface(hydrated_call_sign_in_page), id="call-hydrated"),
    pytest.param(Surface(start_page_with_an_open_table, THE_LOBBY_ALLOWANCES), id="start"),
    pytest.param(Surface(error_page), id="page-not-found"),
]


@pytest.mark.parametrize("language", FURTHER_LANGUAGES)
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("surface", SURFACES)
def test_each_page_off_the_table_passes_the_render_pass_in_each_further_language(
    open_person: Callable[..., Page],
    open_in_language: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    surface: Surface,
    size: Size,
    language: Language,
) -> None:
    visit = Visit(open_person, open_in_language, e2e_server, member_of, page_errors, language, size)

    assert_render_pass_of_each_text(surface.open(visit), language, surface.allowances)
