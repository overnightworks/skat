import json
import re
import uuid
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from playwright.sync_api import Locator, expect
from sqlalchemy import select

from skat.store.schema import tables
from skat.table.records import SERIES_LENGTH_DEFAULT, TABLE_ID_PATTERN
from skat.web.calling import TABLE_AGENT_CALL_SUFFIX, TABLE_AGENTS_SUFFIX
from skat.web.rule_sets import RULE_SETS_PATH
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLE_PAGE_PREFIX, TABLE_SIT_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.browser import NEW_TABLE_BUTTON, serving
from tests.e2e.support.looks import SEAT_ATTRIBUTE, Family, Look, on_its_look
from tests.support.polling import poll_until

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from playwright.sync_api import Page, Request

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


def wait_for_table_end(server: RunningServer, table_id: str, within_seconds: float) -> None:
    """Waits until the server has ended the table, which it does by itself after the wait its settings name."""

    def ended() -> bool:
        with server.engine.connect() as connection:
            return connection.execute(select(tables.c.ended_at).where(tables.c.id == table_id)).scalar_one() is not None

    poll_until(ended, within=within_seconds, what=f"table {table_id}'s end")


def events_requests_of(person: Page) -> list[str]:
    """The requests for a table's stream, from now on; the start page's own list stream is none of them."""
    requests: list[str] = []

    def record(request: Request) -> None:
        path = urlsplit(request.url).path
        if path.startswith(f"{TABLES_PATH}/") and path.endswith(TABLE_EVENTS_SUFFIX):
            requests.append(request.url)

    person.on("request", record)
    return requests


def open_start_page(person: Page, server: RunningServer) -> Page:
    open_from_the_page(person, server, "/")
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    return person


def open_table_with_options(
    person: Page, server: RunningServer, session: RawSession, options: Mapping[str, object]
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


def table_answer(person: Page, server: RunningServer, table_id: str) -> dict[str, Any]:
    """What the server answers `person` for the table: the chairs and the hand as that person may see them."""
    return person.request.get(f"{server.base_url}{TABLES_PATH}/{table_id}", max_retries=RESET_RETRIES).json()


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

    def named_agent() -> dict | None:
        rows = person.request.get(agents, max_retries=RESET_RETRIES).json()["rows"]
        return next((row for row in rows if row["name"] == agent_name), None)

    named = poll_until(named_agent, within=seconds, pause=serving(person), what=f"the table's list naming {agent_name}")
    answer = person.request.post(
        f"{agents}/{named['key']}{TABLE_AGENT_CALL_SUFFIX}", headers=headers, max_retries=RESET_RETRIES
    )
    assert answer.ok, answer.text()


def sit_through_the_api(person: Page, server: RunningServer, path: str, seat: int) -> None:
    """The person takes the chair at `seat` of the table at `path` behind the page, as their other device would."""
    answer = person.request.post(
        f"{server.base_url}{TABLES_PATH}/{table_id_of(path)}{TABLE_SIT_SUFFIX}",
        data={"command_id": uuid.uuid4().hex, "seat": seat},
        headers={"Origin": server.base_url},
        max_retries=RESET_RETRIES,
    )
    assert answer.ok, answer.text()


_CHAIRS = {Look.TODAY: old_surface.chairs, Look.LAMPE: lampe.chairs}
_OWN_CHAIR = {Look.TODAY: old_surface.own_chair, Look.LAMPE: lampe.own_chair}
_TURN_CHAIR = {Look.TODAY: old_surface.turn_chair, Look.LAMPE: lampe.turn_chair}
_TURN_AT_THE_OWN_CHAIR = {
    Look.TODAY: old_surface.expect_the_turn_at_the_own_chair,
    Look.LAMPE: lampe.expect_the_turn_at_the_own_chair,
}
_OWN_CHAIR_OFF_TURN = {
    Look.TODAY: old_surface.expect_the_own_chair_off_turn,
    Look.LAMPE: lampe.expect_the_own_chair_off_turn,
}
_POSITION_MARKS = {Look.TODAY: old_surface.position_marks, Look.LAMPE: lampe.position_marks}
_WATCHERS = {Look.TODAY: old_surface.watchers, Look.LAMPE: lampe.watchers}
_PLATE = {Look.TODAY: old_surface.plate, Look.LAMPE: lampe.plate}
_AGENT_MARK = {Look.TODAY: old_surface.agent_mark, Look.LAMPE: lampe.agent_mark}
_CHAIR = {Look.TODAY: old_surface.chair, Look.LAMPE: lampe.chair}


def chairs_of(person: Scope) -> Locator:
    """The chairs the page draws, which a page without a table draws none of."""
    return on_its_look(person, Family.CHAIRS, _CHAIRS)(person)


def bar_links_of(person: Scope) -> Locator:
    """The links of the bar at the head of the page: the lobby key, and nothing else that leads away."""
    return on_its_look(person, Family.FRAME, {Look.TODAY: old_surface.bar_links, Look.LAMPE: lampe.bar_links})(person)


def own_chair_of(person: Scope) -> Locator:
    """The viewer's own chair, which a watcher has none of."""
    return on_its_look(person, Family.CHAIRS, _OWN_CHAIR)(person)


def expect_the_table_shown(person: Scope) -> None:
    """The page has drawn the table its stream brought."""
    expect(chairs_of(person)).to_have_count(3)


def expect_the_turn_at(person: Scope, seat: int) -> None:
    expect(turn_chair_of(person)).to_have_attribute(SEAT_ATTRIBUTE, str(seat))


def turn_chair_of(person: Scope) -> Locator:
    """The chairs the page marks on turn."""
    return on_its_look(person, Family.CHAIRS, _TURN_CHAIR)(person)


def failure_note(person: Page, sentence: str) -> Locator:
    """The status line of the page that says `sentence`, as a refused tap leaves it."""
    return person.get_by_role("status").filter(has_text=sentence)


def expect_nobody_on_turn(person: Scope) -> None:
    expect(turn_chair_of(person)).to_have_count(0)


def expect_the_turn_at_the_own_chair(person: Scope) -> None:
    on_its_look(person, Family.CHAIRS, _TURN_AT_THE_OWN_CHAIR)(person)


def expect_the_own_chair_off_turn(person: Scope) -> None:
    on_its_look(person, Family.CHAIRS, _OWN_CHAIR_OFF_TURN)(person)


def position_marks_of(person: Scope) -> Locator:
    """The marks that tell each chair's position in the hand dealt."""
    return on_its_look(person, Family.CHAIRS, _POSITION_MARKS)(person)


def expect_a_hand_dealt(person: Scope) -> None:
    """Every chair tells its position in the hand dealt."""
    expect(position_marks_of(person)).to_have_count(3)


def expect_every_page_to_show_the_turn_at(people: Iterable[Page], seat: int) -> None:
    """Every page has drawn the table and the turn at `seat`, as the server tells it after an arrangement by API."""
    for person in people:
        expect_the_table_shown(person)
        expect_the_turn_at(person, seat)


def own_seat(person: Scope) -> int:
    return int(own_chair_of(person).get_attribute(SEAT_ATTRIBUTE) or "")


def expect_the_own_chair_at(person: Scope, seat: int) -> None:
    expect(own_chair_of(person)).to_have_attribute(SEAT_ATTRIBUTE, str(seat))


def watchers_of(person: Page) -> Locator:
    """The count of people who watch, which a page shows only from a table its own stream brought."""
    return on_its_look(person, Family.SEATS, _WATCHERS)(person)


def plate_of(person: Scope, seat: int) -> Locator:
    return on_its_look(person, Family.CHAIRS, _PLATE)(person, seat)


def agent_mark_of(person: Scope, seat: int) -> Locator:
    """The mark on the plate of the chair at `seat` that tells an agent holds it."""
    return on_its_look(person, Family.CHAIRS, _AGENT_MARK)(person, seat)


def sit_in(person: Scope, seat: int) -> None:
    """The person taps the key of the free chair at `seat`; while a hand runs a question follows."""
    chair_of(person, seat).get_by_role("button", name=SIT_DOWN).click()


# Keeps every stream the page opens, so a test can drop them as a network that cuts them would.
KEEP_THE_STREAMS = """(() => {
    const Native = window.EventSource;
    window.tableStreams = [];
    window.EventSource = class extends Native {
        constructor(...given) {
            super(...given);
            window.tableStreams.push(this);
        }
    };
})();"""


def drop_the_streams(person: Page) -> None:
    """Every stream the page opened fails at once, as when the network cuts it; the page then asks again by itself."""
    person.evaluate("() => window.tableStreams.forEach((stream) => stream.dispatchEvent(new Event('error')))")


def mark_page(person: Page) -> None:
    person.evaluate("window.keptAcrossUpdates = true")


def assert_never_reloaded(*people: Page) -> None:
    for person in people:
        assert person.evaluate("window.keptAcrossUpdates") is True


def chair_of(person: Scope, seat: int) -> Locator:
    return on_its_look(person, Family.CHAIRS, _CHAIR)(person, seat)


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
