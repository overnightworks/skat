"""A person refused a chair because an agent sits at the table reads the kit's sentence, at the table on each look and
from the lobby, where a phone shows it in view beside the table she tapped: while she has not said yes to agents its
marked word links to the page the refusal names, and while no list of who said yes is known it says agents are
unavailable.
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from skat.table.records import SERIES_LENGTH_DEFAULT
from skat.web.mcp import SIT_DOWN_TOOL
from skat.web.tables import TABLE_SIT_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.browser_coverage import served_from
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.people import DESKTOP, PHONE, McpAgent
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.server import skat_on_new_database
from tests.e2e.support.tables import open_new_table, open_start_page, sit_in, table_id_of, watch
from tests.web.support.sharing import ServedList

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from playwright.sync_api import Locator, Page

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

NOT_KNOWN_YES = kit_text("seatRefusal.notKnownYes")
AGENTS_UNAVAILABLE = kit_text("seatRefusal.agentsUnavailable")
FREE_SEAT = 2
AGENT_SEAT = 3
# More tables than a phone's screen shows at once.
OWN_TABLES = 5


@pytest.fixture(scope="module")
def sharing_list() -> ServedList:
    """The list of who said yes to agents, valid for as long as the module runs."""
    return ServedList(valid_until=datetime.now(UTC) + timedelta(days=1))


@pytest.fixture(scope="module")
def e2e_server(tmp_path_factory: pytest.TempPathFactory, sharing_list: ServedList) -> Iterator[RunningServer]:
    """A Skat of the module's own that reads the list."""
    with skat_on_new_database(tmp_path_factory, sharing_list=sharing_list) as server:
        yield server


@pytest.fixture
def served(sharing_list: ServedList) -> Iterator[ServedList]:
    """The list, valid again once the test ends."""
    yield sharing_list
    sharing_list.lapsed = False


def table_with_an_agent(
    owner: Page, server: RunningServer, member_of: Callable[[Page], SignedInMember], served: ServedList
) -> str:
    """The path of a table the owner, who said yes to agents, opened and an agent then sat down at."""
    served.yes.add(member_of(owner).account.id)
    path = open_new_table(owner, server)
    agent = McpAgent(server, f"agent-subject-{table_id_of(path)}")
    agent.request("tools/list")
    sat_failed, answer = agent.call(
        SIT_DOWN_TOOL, table_id=table_id_of(path), seat=AGENT_SEAT, command_id=f"refusal-{table_id_of(path)}"
    )
    assert not sat_failed, answer
    return path


def refused_choice_url(person: Page, tap: Callable[[], None]) -> str:
    """The page where she says yes to agents, as the refusal of the sit that `tap` asks for names it."""
    with person.expect_response(lambda response: response.url.endswith(TABLE_SIT_SUFFIX)) as refused:
        tap()
    assert refused.value.status == 409
    return refused.value.json()["choice_url"]


def refused_guest(
    open_person: Callable[..., Page], username: str, page_errors: list[str], device: Mapping[str, object] = DESKTOP
) -> Page:
    # The browser logs every 409 as a console error; the guest's refusal is the point of these tests.
    return record_page_errors(open_person(username=username, **device), page_errors, console=False)


def open_own_tables(person: Page, server: RunningServer, member_of: Callable[[Page], SignedInMember]) -> list[str]:
    """The ids of the tables the person opens through the API, which her lobby lists above the open ones."""
    session = RawSession(server, member_of(person))
    opening = {"series_length": SERIES_LENGTH_DEFAULT}
    return [
        json.loads(session.post(TABLES_PATH, {**opening, "command_id": uuid.uuid4().hex}))["id"]
        for _ in range(OWN_TABLES)
    ]


def shown_on_top(shown: Locator) -> bool:
    """Whether the point at the centre of `shown` hits it, so nothing the page draws covers it there."""
    return shown.evaluate(
        """shown => {
            const box = shown.getBoundingClientRect();
            return shown.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
        }"""
    )


def sit_key_in_lobby(guest: Page, server: RunningServer, owner_name: str) -> Locator:
    """The lobby key that sits the guest at the table `owner_name` opened."""
    open_start_page(guest, server)
    title = text(SOURCE_LANGUAGE, "lobby.title", name=owner_name)
    return guest.get_by_role("button", name=text(SOURCE_LANGUAGE, "lobby.sitAt", title=title))


def sentence(person: Page, words: str) -> Locator:
    """Each place the page says `words`: where it shows them, and where a look also announces them."""
    return person.get_by_text(words, exact=True)


def press_reaches(person: Page, link: Locator, choice_url: str, browser_coverage: BrowserCoverage) -> None:
    """Pressing `link` takes her to the page where she says yes to agents."""
    # The account page lives on the host, outside this server; the browser gets an empty page in its place.
    parts = urlsplit(choice_url)
    with served_from(f"{parts.scheme}://{parts.netloc}", person, browser_coverage, ""):
        link.click()
        expect(person).to_have_url(choice_url)


def test_a_person_not_known_yes_reaches_where_she_says_yes_from_the_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    served: ServedList,
    page_errors: list[str],
    account_name: Callable[[str], str],
    browser_coverage: BrowserCoverage,
) -> None:
    owner = record_page_errors(open_person(username=account_name("Agnes"), **DESKTOP), page_errors)
    path = table_with_an_agent(owner, e2e_server, member_of, served)
    guest = refused_guest(open_person, account_name("Bruno"), page_errors)
    watch(guest, e2e_server, path)

    choice_url = refused_choice_url(guest, lambda: sit_in(guest, FREE_SEAT))

    shown = sentence(guest, NOT_KNOWN_YES).filter(has=guest.get_by_role("link"))
    expect(shown).to_be_visible()
    press_reaches(guest, shown.get_by_role("link"), choice_url, browser_coverage)


def test_a_person_not_known_yes_is_told_in_the_lobby_where_she_says_yes(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    served: ServedList,
    page_errors: list[str],
    account_name: Callable[[str], str],
    browser_coverage: BrowserCoverage,
) -> None:
    owner_name = account_name("Carla")
    owner = record_page_errors(open_person(username=owner_name, **DESKTOP), page_errors)
    table_with_an_agent(owner, e2e_server, member_of, served)
    guest = refused_guest(open_person, account_name("Dieter"), page_errors)
    sit_key = sit_key_in_lobby(guest, e2e_server, owner_name)

    choice_url = refused_choice_url(guest, sit_key.click)

    alert = guest.get_by_role("alert")
    # innerText follows the layout, so it keeps the words around the link in one flowing sentence.
    expect(alert).to_have_js_property("innerText", NOT_KNOWN_YES)
    press_reaches(guest, alert.get_by_role("link"), choice_url, browser_coverage)


def test_a_person_is_told_agents_are_unavailable_while_no_list_is_known(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    served: ServedList,
    page_errors: list[str],
    account_name: Callable[[str], str],
) -> None:
    owner = record_page_errors(open_person(username=account_name("Elsa"), **DESKTOP), page_errors)
    path = table_with_an_agent(owner, e2e_server, member_of, served)
    guest = refused_guest(open_person, account_name("Franz"), page_errors)
    watch(guest, e2e_server, path)
    served.lapse()

    sit_in(guest, FREE_SEAT)

    expect(sentence(guest, AGENTS_UNAVAILABLE).first).to_be_visible()
    expect(sentence(guest, AGENTS_UNAVAILABLE).get_by_role("link")).to_have_count(0)


def test_a_person_is_told_in_the_lobby_that_agents_are_unavailable_while_no_list_is_known(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    served: ServedList,
    page_errors: list[str],
    account_name: Callable[[str], str],
) -> None:
    owner_name = account_name("Greta")
    owner = record_page_errors(open_person(username=owner_name, **DESKTOP), page_errors)
    table_with_an_agent(owner, e2e_server, member_of, served)
    guest = refused_guest(open_person, account_name("Hans"), page_errors)
    sit_key = sit_key_in_lobby(guest, e2e_server, owner_name)
    served.lapse()

    sit_key.click()

    alert = guest.get_by_role("alert")
    expect(alert).to_have_js_property("innerText", AGENTS_UNAVAILABLE)
    expect(alert.get_by_role("link")).to_have_count(0)


def test_a_refused_sit_on_a_phone_shows_its_sentence_in_view_and_clear_of_the_new_table_button(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    served: ServedList,
    page_errors: list[str],
    account_name: Callable[[str], str],
) -> None:
    owner_name = account_name("Ida")
    owner = record_page_errors(open_person(username=owner_name, **DESKTOP), page_errors)
    table_with_an_agent(owner, e2e_server, member_of, served)
    guest = refused_guest(open_person, account_name("Jakob"), page_errors, PHONE)
    open_own_tables(guest, e2e_server, member_of)
    sit_key = sit_key_in_lobby(guest, e2e_server, owner_name)
    # She scrolls until the table's free chair stands at the foot of the list, just above the new-table button.
    sit_key.evaluate("key => key.scrollIntoView({ block: 'end' })")

    sit_key.click()

    alert = guest.get_by_role("alert")
    expect(alert).to_have_js_property("innerText", NOT_KNOWN_YES)
    expect(alert).to_be_in_viewport(ratio=1)
    assert shown_on_top(alert)
