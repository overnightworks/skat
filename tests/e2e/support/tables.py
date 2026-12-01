import json
import re
import time
import uuid
from contextlib import contextmanager
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from playwright.sync_api import Locator, expect

from skat.table.records import SERIES_LENGTH_DEFAULT, TABLE_ID_PATTERN
from skat.web.calling import TABLE_AGENT_CALL_SUFFIX, TABLE_AGENTS_SUFFIX
from skat.web.rule_sets import RULE_SETS_PATH
from skat.web.tables import TABLE_PAGE_PREFIX, TABLE_SIT_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.browser import NEW_TABLE_BUTTON
from tests.e2e.support.listening_agent import PAGE_TURN_MILLISECONDS
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from playwright.sync_api import Page

    from tests.e2e.support.looks import Scope
    from tests.e2e.support.raw_http import RawSession
    from tests.e2e.support.server import RunningServer

OPEN_TABLE = text(SOURCE_LANGUAGE, "start.openTable")
RUNNING_POINTS_SWITCH = text(SOURCE_LANGUAGE, "start.rulePoints")
SIT_DOWN = text(SOURCE_LANGUAGE, "table.sitDown")
NEW_SERIES = text(SOURCE_LANGUAGE, "table.newSeries")
# The browser asks again a few seconds after a failed stream.
RECONNECT_MILLISECONDS = 15_000
# A request on a connection the server closed for idling meets a reset; Playwright retries only that error.
RESET_RETRIES = 3
TABLE_URL = re.compile(rf"{re.escape(TABLE_PAGE_PREFIX)}{TABLE_ID_PATTERN}$")


def click_new_table(person: Page, *, running_points: bool = False) -> str:
    person.get_by_role("button", name=NEW_TABLE_BUTTON).click()
    return open_table_from_sheet(person, running_points=running_points)


def open_table_from_sheet(person: Page, *, running_points: bool) -> str:
    if running_points:
        person.get_by_role("switch", name=RUNNING_POINTS_SWITCH).click()
    person.get_by_role("button", name=OPEN_TABLE).click()
    expect(person).to_have_url(TABLE_URL)
    return urlsplit(person.url).path


def open_new_table(person: Page, server: RunningServer, *, running_points: bool = False) -> str:
    open_new_table_sheet(person, server)
    return open_table_from_sheet(person, running_points=running_points)


def open_from_the_page(person: Page, server: RunningServer, path: str) -> None:
    """The page itself goes to `path`, as a link it follows would take it.

    The browser coverage collector answers a Playwright navigation away from a page with app code with a 204 that
    aborts it; a navigation the page starts itself is taken and re-issued.
    """
    person.evaluate("address => location.assign(address)", f"{server.base_url}{path}")


def open_start_page(person: Page, server: RunningServer) -> Page:
    open_from_the_page(person, server, "/")
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    return person


def open_table_with_options(
    person: Page, server: RunningServer, session: RawSession, options: dict[str, object]
) -> str:
    """A table opened through the API with the rule options a test names; its opener's page watches it."""
    opened = json.loads(
        session.post(
            TABLES_PATH,
            {"command_id": uuid.uuid4().hex, "series_length": SERIES_LENGTH_DEFAULT, "options": options},
        )
    )
    path = f"{TABLE_PAGE_PREFIX}{opened['id']}"
    watch(person, server, path)
    return path


@contextmanager
def until_the_agents_are_read(person: Page) -> Iterator[None]:
    """Waits, once the block has run, for the page's first read of the agents, which the page makes once its stream
    brings the first table; a read still on its way when the table ends is answered 404 and the browser logs that.
    """
    with person.expect_response(lambda response: urlsplit(response.url).path.endswith(TABLE_AGENTS_SUFFIX)):
        yield


def save_rule_set(session: RawSession, name: str, options: dict[str, object]) -> None:
    """A rule set saved through the API in the person's own session, as an agent or another page would save it."""
    session.post(RULE_SETS_PATH, {"name": name, "options": options})


def table_id_of(path: str) -> str:
    return path.removeprefix(TABLE_PAGE_PREFIX)


def watch(person: Page, server: RunningServer, path: str) -> None:
    person.goto(f"{server.base_url}{path}")
    expect_the_table_shown(person)


def watch_until_the_agents_are_read(person: Page, server: RunningServer, path: str) -> None:
    with until_the_agents_are_read(person):
        watch(person, server, path)


def call_through_the_api(person: Page, server: RunningServer, path: str, agent_name: str, seconds: float) -> None:
    """The person calls the listening agent `agent_name` to the table at `path` behind the page, as the agents panel
    does, once the table's list names it: the list is read again until then, for at most `seconds`.
    """
    agents = f"{server.base_url}{TABLES_PATH}/{table_id_of(path)}{TABLE_AGENTS_SUFFIX}"
    headers = {"Origin": server.base_url}
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        rows = person.request.get(agents, max_retries=RESET_RETRIES).json()["rows"]
        if named := [row for row in rows if row["name"] == agent_name]:
            answer = person.request.post(
                f"{agents}/{named[0]['key']}{TABLE_AGENT_CALL_SUFFIX}", headers=headers, max_retries=RESET_RETRIES
            )
            assert answer.ok, answer.text()
            return
        person.wait_for_timeout(PAGE_TURN_MILLISECONDS)
    message = f"the table's list never named {agent_name}"
    raise AssertionError(message)


def sit_through_the_api(person: Page, server: RunningServer, path: str, seat: int) -> None:
    """The person takes the chair at `seat` of the table at `path` behind the page, as their other device would."""
    answer = person.request.post(
        f"{server.base_url}{TABLES_PATH}/{table_id_of(path)}{TABLE_SIT_SUFFIX}",
        data={"command_id": uuid.uuid4().hex, "seat": seat},
        headers={"Origin": server.base_url},
        max_retries=RESET_RETRIES,
    )
    assert answer.ok, answer.text()


def expect_the_table_shown(person: Scope) -> None:
    """The page has drawn the table its stream brought."""
    on_its_look(
        person,
        Family.CHAIRS,
        {Look.TODAY: old_surface.expect_the_table_shown, Look.LAMPE: lampe.expect_the_table_shown},
    )(person)


def expect_the_turn_at(person: Scope, seat: int) -> None:
    on_its_look(
        person, Family.CHAIRS, {Look.TODAY: old_surface.expect_the_turn_at, Look.LAMPE: lampe.expect_the_turn_at}
    )(person, seat)


def turn_chair_of(person: Scope) -> Locator:
    """The chairs the page marks on turn."""
    return on_its_look(person, Family.CHAIRS, {Look.TODAY: old_surface.turn_chair, Look.LAMPE: lampe.turn_chair})(
        person
    )


def expect_nobody_on_turn(person: Scope) -> None:
    expect(turn_chair_of(person)).to_have_count(0)


def expect_the_turn_at_the_own_chair(person: Scope) -> None:
    on_its_look(
        person,
        Family.CHAIRS,
        {
            Look.TODAY: old_surface.expect_the_turn_at_the_own_chair,
            Look.LAMPE: lampe.expect_the_turn_at_the_own_chair,
        },
    )(person)


def expect_the_own_chair_off_turn(person: Scope) -> None:
    on_its_look(
        person,
        Family.CHAIRS,
        {Look.TODAY: old_surface.expect_the_own_chair_off_turn, Look.LAMPE: lampe.expect_the_own_chair_off_turn},
    )(person)


def position_marks_of(person: Scope) -> Locator:
    """The marks that tell each chair's position in the hand dealt."""
    return on_its_look(
        person, Family.CHAIRS, {Look.TODAY: old_surface.position_marks, Look.LAMPE: lampe.position_marks}
    )(person)


def expect_a_hand_dealt(person: Scope) -> None:
    """Every chair tells its position in the hand dealt."""
    expect(position_marks_of(person)).to_have_count(3)


def expect_every_page_to_show_the_turn_at(people: Iterable[Page], seat: int) -> None:
    """Every page has drawn the table and the turn at `seat`, as the server tells it after an arrangement by API."""
    for person in people:
        expect_the_table_shown(person)
        expect_the_turn_at(person, seat)


def own_seat(person: Scope) -> int:
    return on_its_look(person, Family.CHAIRS, {Look.TODAY: old_surface.own_seat, Look.LAMPE: lampe.own_seat})(person)


def expect_the_own_chair_at(person: Scope, seat: int) -> None:
    on_its_look(
        person,
        Family.CHAIRS,
        {Look.TODAY: old_surface.expect_the_own_chair_at, Look.LAMPE: lampe.expect_the_own_chair_at},
    )(person, seat)


def watchers_of(person: Page) -> Locator:
    """The count of people who watch, which a page shows only from a table its own stream brought."""
    return on_its_look(person, Family.SEATS, {Look.TODAY: old_surface.watchers, Look.LAMPE: lampe.watchers})(person)


def plate_of(person: Scope, seat: int) -> Locator:
    return on_its_look(person, Family.CHAIRS, {Look.TODAY: old_surface.plate, Look.LAMPE: lampe.plate})(person, seat)


def sit_in(person: Scope, seat: int) -> None:
    """The person taps the key of the free chair at `seat`; while a hand runs a question follows."""
    chair_of(person, seat).get_by_role("button", name=SIT_DOWN).click()


def mark_page(person: Page) -> None:
    person.evaluate("window.keptAcrossUpdates = true")


def assert_never_reloaded(*people: Page) -> None:
    for person in people:
        assert person.evaluate("window.keptAcrossUpdates") is True


def chairs_of(person: Scope) -> Locator:
    return on_its_look(person, Family.CHAIRS, {Look.TODAY: old_surface.chairs, Look.LAMPE: lampe.chairs})(person)


def chair_of(person: Scope, seat: int) -> Locator:
    return on_its_look(person, Family.CHAIRS, {Look.TODAY: old_surface.chair, Look.LAMPE: lampe.chair})(person, seat)


def lobby_entry(person: Page, path: str) -> Locator:
    """The lobby's entry that opens the table at `path`."""
    return person.get_by_role("link").and_(person.locator(f"[href='{path}']"))


def lobby_turn_chair(entry: Locator) -> Locator:
    """The chair of a lobby entry whose turn it is; the page hides the mark from assistive technology, so no role or
    name carries it.
    """
    return entry.locator(".lobby-seat.turn")


def lobby_turn_name(entry: Locator) -> Locator:
    """The name on the plate of the chair of a lobby entry whose turn it is."""
    return lobby_turn_chair(entry).locator(".lobby-plate b")


def open_new_table_sheet(person: Page, server: RunningServer) -> None:
    person.goto(f"{server.base_url}/")
    person.get_by_role("button", name=NEW_TABLE_BUTTON).click()
