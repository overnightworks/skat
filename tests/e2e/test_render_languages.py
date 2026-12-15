"""Skat in each further language: every surface passes design's render pass at each of its standard sizes."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, get_args
from urllib.parse import quote

import pytest
from design.testing import STANDARD_SIZES, assert_render_pass
from design.words import text as kit_text
from playwright.sync_api import Page, expect

from skat.web.constants import (
    AUTH_CALLBACK_PATH,
    AUTH_START_PATH,
    CALL_SIGN_IN_PATH,
    LOGIN_PATH,
    NO_ACCESS_PATH,
    RETURN_PATH_QUERY_NAME,
)
from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import LANGUAGES, SOURCE_LANGUAGE, WORDS, Key, text
from tests.e2e.support import old_surface
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.declaring import DEFAULT_JOINERS, DEFAULT_OPENER, DeclaringTable
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.kontra import KONTRA_OPTIONS, kontra_table, say_kontra_as_an_opponent
from tests.e2e.support.lampe import room
from tests.e2e.support.looks import Look, show_on
from tests.e2e.support.people import PERSON_ADDRESS_BASE, person_address_offsets
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.tables import (
    expect_the_table_shown,
    open_new_table,
    open_table_with_options,
    sit_in,
    table_id_of,
    watch,
)
from tests.support.played_game import CARDS_IN_A_GAME

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping

    from design.testing import Size
    from playwright.sync_api import Browser, BrowserContext

    from skat.web.words import Language
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

FURTHER_LANGUAGES: list[Language] = [language for language in LANGUAGES if language != SOURCE_LANGUAGE]
SIZES = [pytest.param(size, id=f"{size['width']}x{size['height']}") for size in STANDARD_SIZES]
CATALOG_KEYS: tuple[str, ...] = get_args(Key.__value__)
FORGED_CALLBACK = f"{AUTH_CALLBACK_PATH}?state=forged&code=x"
ROUTE_THAT_DOES_NOT_EXIST = "/no-such-page"
A_NAME_THAT_FILLS_ITS_PLATE = "bartholomaeus-reichenbach"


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


@pytest.fixture
def open_in_language(
    browser: Browser,
    browser_context_args: dict[str, Any],
    e2e_server: RunningServer,
    page_errors: list[str],
    look: Look,
) -> Iterator[Callable[..., Page]]:
    """A page of a person who already sits at a table, in a language, on the test's look: the same account in a context
    of its own."""
    contexts: list[BrowserContext] = []

    def open_page(member: SignedInMember, language: Language, device: dict[str, Any]) -> Page:
        address = str(PERSON_ADDRESS_BASE + next(person_address_offsets))
        context = browser.new_context(
            **{
                **browser_context_args,
                "locale": language,
                "reduced_motion": "reduce",
                "extra_http_headers": {"X-Forwarded-For": address},
                **device,
            }
        )
        contexts.append(context)
        show_on(context, look)
        context.add_cookies(member.session.browser_cookies(e2e_server.host))
        return record_page_errors(context.new_page(), page_errors)

    yield open_page
    for context in contexts:
        context.close()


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
    # An open table, so the page shows the words of a lobby entry too, with a name that fills the nameplate of the
    # row's last chair, so that plate hangs over the row's edge.
    opener = visit.open_person()
    path = open_table_with_options(opener, visit.server, RawSession(visit.server, visit.member_of(opener)), {})
    sitter = visit.open_person(username=A_NAME_THAT_FILLS_ITS_PLATE)
    watch(sitter, visit.server, path)
    sit_in(sitter, 3)
    person = visit.open_signed_in()
    person.goto(f"{visit.server.base_url}/")
    expect(person.get_by_role("button", name=text(visit.language, "start.newTable"))).to_be_visible()
    expect(person.get_by_text(A_NAME_THAT_FILLS_ITS_PLATE).first).to_be_attached()
    return person


def error_page(visit: Visit) -> Page:
    person = visit.open_signed_in(console=False)
    person.route(
        f"{visit.server.base_url}{ROUTE_THAT_DOES_NOT_EXIST}",
        lambda route: route.fulfill(response=route.fetch(url=f"{visit.server.base_url}/")),
    )
    person.goto(f"{visit.server.base_url}{ROUTE_THAT_DOES_NOT_EXIST}")
    expect(person.get_by_text(text(visit.language, "app.pageNotFound"))).to_be_visible()
    return person


def table_while_bidding(visit: Visit) -> Page:
    opener = record_page_errors(visit.open_person(username=DEFAULT_OPENER, **visit.device), visit.page_errors)
    path = open_new_table(opener, visit.server)
    for seat, username in zip((2, 3), DEFAULT_JOINERS, strict=True):
        joiner = record_page_errors(visit.open_person(username=username, **visit.device), visit.page_errors)
        watch(joiner, visit.server, path)
        sit_in(joiner, seat)
    reader = visit.read_the_table(visit.member_of(opener), table_id_of(path))
    expect(reader.get_by_text(text(visit.language, "table.bidding"))).to_be_visible()
    return reader


def table_while_the_declarer_declares(visit: Visit) -> Page:
    table = DeclaringTable(visit.open_person, visit.server, visit.member_of, visit.page_errors, visit.device)
    table.declare_through_the_api(action="take")
    reader = visit.read_the_table(visit.member_of(table.declarer), table.table_id)
    expect(reader.get_by_role("button", name=text(visit.language, "declare.putBack"))).to_be_visible()
    return reader


def table_in_play_with_a_kontra_said(visit: Visit) -> Page:
    table = deal_playing_table(
        visit.open_person,
        visit.server,
        visit.member_of,
        visit.page_errors,
        visit.device,
        declaring=kontra_table(KONTRA_OPTIONS),
    )
    say_kontra_as_an_opponent(table)
    seat = table.seat_at["middlehand"]
    reader = visit.read_the_table(visit.member_of(table.pages[seat]), table.declaring.table_id)
    expect(reader.get_by_text(text(visit.language, "kontra.kontra"), exact=False).first).to_be_visible()
    return reader


def table_on_a_result(*, waiting: bool) -> Callable[[Visit], Page]:
    """A played-out table on its result, with the forehand's weiter bar waiting for the others where `waiting`."""

    def open_it(visit: Visit) -> Page:
        table = deal_playing_table(visit.open_person, visit.server, visit.member_of, visit.page_errors, visit.device)
        table.play_out(CARDS_IN_A_GAME)
        seat = table.seat_at["forehand"]
        if waiting:
            table.ready_through_the_api(seat)
        reader = visit.read_the_table(visit.member_of(table.pages[seat]), table.declaring.table_id)
        expect(old_surface.result_card(reader)).to_be_visible()
        if waiting:
            expect(reader.get_by_text(text(visit.language, "table.waitingFor", names="").strip()).first).to_be_visible()
        return reader

    return open_it


@dataclass(frozen=True)
class Surface:
    """A surface that opens itself and awaits its own ready sign, and the regions of it that may overflow, each with
    the reason it may."""

    open: Callable[[Visit], Page]
    allow_overflow: Mapping[str, str] = field(default_factory=dict[str, str])
    on_the_table: bool = False


THE_LOBBY_BADGE = {".lobby-badge": "The count of the waiting tables sits on the corner of the lobby key's round face."}
THE_LOBBY_OVERFLOWS = {
    ".lobby-row": "A seat's nameplate hangs over the seat's edges, and the outer seats' plates over the row's, into the"
    " card's padding.",
    **THE_LOBBY_BADGE,
}
THE_TABLE_OVERFLOWS = {
    **THE_LOBBY_BADGE,
    ".menu-key": "The menu key's tap target reaches past its round glass on each side.",
    ".lamp": "The lamp stands on the felt's edge and reaches past it, and the pool of light under it is wider than the"
    " lamp itself.",
    ".lobby-key > b": "The count of the waiting tables rides the lobby key's corner in lampe's surface.",
    ".chair[data-turn='true'] .portrait": "The brass ring and the pool of light of the chair on turn reach past its"
    " portrait.",
    ".seat-stamp": "In lampe's surface the stamp of a Kontra or Re word hangs over its chair's edge.",
    ".skat-card": "The skat's two cards lie turned, so their corners reach past the skat's box.",
    ".chair:is(:nth-child(1), :nth-child(2))": "On a wide screen the far chairs stand past the stage's edges over the"
    " felt's round ends, where the scenes draw them.",
    ".chair .mark": "A chair's marks hang over its edges.",
    ".chair .coaster": "A chair's result coaster lies over its corner.",
    ".own-hand .card": "The hand fans its cards, so the outer ones turn past the hand's box.",
    ".result .stamp": "The result's stamp is tilted, so its corners reach past its row.",
}

# The one text of each region carries the name a player typed: the game line names the declarer.
USER_CONTENT = (".game-name", ".game > span")

# Findings the render pass raises on skat's own English text until design#530 narrows what a gap matches: the German
# possessive "{name}s" equals any English text ending in an s. The chair's label holds a typed name beside skat's words
# and the skat's label holds none, so neither region can be named user content.
KNOWN_FINDINGS = frozenset({'text of "de" in aria-label: div.chair', 'text of "de" in aria-label: div.skat'})


def assert_render_pass_but_for_known_findings(page: Page, language: Language, allow_overflow: Iterable[str]) -> None:
    try:
        assert_render_pass(
            page,
            language=language,
            keys=CATALOG_KEYS,
            words=WORDS,
            allow_overflow=allow_overflow,
            user_content=USER_CONTENT,
        )
    except AssertionError as findings:
        unknown = [line for line in str(findings).splitlines()[1:] if line.removeprefix("- ") not in KNOWN_FINDINGS]
        if unknown:
            raise


SURFACES = [
    pytest.param(Surface(sign_in_page(LOGIN_PATH, 200, "signIn.logIn")), id="signed-out"),
    pytest.param(Surface(sign_in_page(CALL_SIGN_IN_PATH, 200, "signIn.logIn")), id="call"),
    pytest.param(Surface(sign_in_page(FORGED_CALLBACK, 403, "signIn.tryAgain")), id="login-failed"),
    pytest.param(Surface(sign_in_page(NO_ACCESS_PATH, 200, "signIn.logOut")), id="no-access"),
    pytest.param(Surface(hydrated_call_sign_in_page), id="call-hydrated"),
    pytest.param(Surface(start_page_with_an_open_table, THE_LOBBY_OVERFLOWS), id="start"),
    pytest.param(Surface(error_page), id="page-not-found"),
    pytest.param(Surface(table_while_bidding, THE_TABLE_OVERFLOWS, on_the_table=True), id="table-bidding"),
    pytest.param(
        Surface(table_while_the_declarer_declares, THE_TABLE_OVERFLOWS, on_the_table=True), id="table-declaring"
    ),
    pytest.param(Surface(table_in_play_with_a_kontra_said, THE_TABLE_OVERFLOWS, on_the_table=True), id="table-kontra"),
    pytest.param(Surface(table_on_a_result(waiting=False), THE_TABLE_OVERFLOWS, on_the_table=True), id="table-result"),
    pytest.param(
        Surface(table_on_a_result(waiting=True), THE_TABLE_OVERFLOWS, on_the_table=True), id="table-weiter-bar-waiting"
    ),
]


@pytest.mark.parametrize("language", FURTHER_LANGUAGES)
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("surface", SURFACES)
def test_each_surface_passes_the_render_pass_in_each_further_language(
    open_person: Callable[..., Page],
    open_in_language: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    surface: Surface,
    size: Size,
    language: Language,
    look: Look,
) -> None:
    visit = Visit(open_person, open_in_language, e2e_server, member_of, page_errors, language, size)

    page = surface.open(visit)

    if surface.on_the_table:
        expect(room(page)).to_have_count(int(look is Look.LAMPE))

    assert_render_pass_but_for_known_findings(page, language, surface.allow_overflow.keys())
