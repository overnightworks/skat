import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, expect
from sqlalchemy import select, update

from skat.store.game_list import append_game_list
from skat.store.schema import tables
from skat.store.tables import PostgresTableTransactions
from skat.table.records import OccupantKind
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.settings import DEFAULT_ENDED_TABLE_DAYS
from skat.web.tables import TABLE_PAGE_PREFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.browser import LEGAL_LINKS, NEW_TABLE_BUTTON, record_page_errors
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.series import game_list
from tests.e2e.support.server import skat_on_new_database
from tests.e2e.support.tables import (
    assert_never_reloaded,
    click_new_table,
    events_requests_of,
    mark_page,
    open_new_table,
    sit_in,
    table_id_of,
    watch_until_the_agents_are_read,
    watchers_of,
)
from tests.support.ended_tables import end_as_an_opener_closed_it
from tests.support.played_game import an_entry
from tests.support.signed_in import new_account, seed_member

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from skat.table.game_list import ListEntry
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

EMPTY_TABLE_SECONDS = 2
ENDS_WITHIN_SECONDS = EMPTY_TABLE_SECONDS + 20
UNPLAYED_DAYS = 2
# How often the server looks for dealt tables nobody has played at for the days; the hour of a real run is no wait.
UNPLAYED_SWEEP_SECONDS = 1
POLL_SECONDS = 0.2
# The wait of a browser's stream before it asks again, with room to spare.
RECONNECT_WINDOW_MILLISECONDS = 6_000
# The scenes `s3-idle` and `s3-missing` name the wait and the table in these words.
CLOSED_HEADING = text(SOURCE_LANGUAGE, "closed.emptySeconds", count=EMPTY_TABLE_SECONDS)
UNPLAYED_HEADING = text(SOURCE_LANGUAGE, "closed.unplayedDays", count=UNPLAYED_DAYS)
NOT_FOUND_HEADING = text(SOURCE_LANGUAGE, "closed.notFound")
MENU = text(SOURCE_LANGUAGE, "table.menu")
LEGAL_NAMES = [text(SOURCE_LANGUAGE, key) for key in LEGAL_LINKS]
SHEET_BACK = text(SOURCE_LANGUAGE, "table.sheetBack")
# A point of the room outside the centred panel, where a tap lands on the backdrop of the game sheet.
BESIDE_THE_PANEL = (4, 4)
TOO_MANY_STREAMS = text(SOURCE_LANGUAGE, "table.tooManyStreams")
UNKNOWN_ID = "0" * 32


@pytest.fixture(scope="module")
def e2e_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """This module's Skat, with an empty-table wait and a sweep for unplayed tables short enough to wait out."""
    with skat_on_new_database(
        tmp_path_factory,
        unplayed_sweep_seconds=UNPLAYED_SWEEP_SECONDS,
        empty_table_seconds=EMPTY_TABLE_SECONDS,
        paused_table_days=UNPLAYED_DAYS,
    ) as server:
        yield server


def standings_of(person: Page) -> Locator:
    """The rows of the standings, one per seat; a row of the games is a button."""
    return person.get_by_role("listitem").filter(has_not=person.get_by_role("button"))


def games_of(person: Page) -> Locator:
    return person.get_by_role("listitem").get_by_role("button")


def played_longer_ago_than_the_days(server: RunningServer, table_id: str) -> None:
    last_play = datetime.now(UTC) - timedelta(days=UNPLAYED_DAYS + 1)
    with server.engine.begin() as connection:
        connection.execute(update(tables).where(tables.c.id == table_id).values(last_played_at=last_play))


def expect_the_unplayed_face(person: Page) -> None:
    expect(person.get_by_role("heading", name=UNPLAYED_HEADING)).to_be_visible(timeout=ENDS_WITHIN_SECONDS * 1000)
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()
    for absent in (text(SOURCE_LANGUAGE, "table.sitDown"), text(SOURCE_LANGUAGE, "table.reconnecting")):
        expect(person.get_by_text(absent)).to_be_hidden()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_dealt_table_nobody_played_at_for_the_days_shows_its_end_to_every_open_page_and_on_its_old_link(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    anna, ben, cleo, dora, erik = (
        record_page_errors(open_person(username=name, **form_factor), page_errors)
        for name in ("anna", "ben", "cleo", "dora", "erik")
    )
    path = open_new_table(anna, e2e_server)
    for seat, person in ((2, ben), (3, cleo)):
        watch_until_the_agents_are_read(person, e2e_server, path)
        sit_in(person, seat)
    watch_until_the_agents_are_read(dora, e2e_server, path)
    expect(old_surface.card_faces(anna).first).to_be_visible()
    open_pages = (anna, ben, cleo, dora)
    # A page asks for the table's agents when its stream brings its first table; the table ends only after all have.
    for person in open_pages:
        expect(watchers_of(person)).to_have_text("1")
    for person in open_pages:
        mark_page(person)

    played_longer_ago_than_the_days(e2e_server, table_id_of(path))

    for person in open_pages:
        expect_the_unplayed_face(person)
    assert_never_reloaded(*open_pages)
    old_link = f"{e2e_server.base_url}{path}"
    # The coverage collector answers a goto of a page that runs the app with a 204, so a page at the link reloads it.
    for person, open_old_link in (
        (anna, anna.reload),
        (dora, dora.reload),
        (erik, lambda: erik.goto(old_link)),
    ):
        requests = events_requests_of(person)
        open_old_link()
        expect_the_unplayed_face(person)
        assert requests == []


CLOSER_NAME = "Dora"


def close_a_table_an_opener_made(
    server: RunningServer, command_id: str, games: tuple[ListEntry, ...], ended_at: datetime
) -> tuple[str, str]:
    """A table an opener created, with the games, closed by the opener at `ended_at`; its id and the closer's name."""
    opener = RawSession(
        server, seed_member(server.stores, server.config, account=new_account(server.stores, server.config))
    )
    table_id = json.loads(opener.post(TABLES_PATH, {"command_id": command_id, "series_length": 36}))["id"]
    if games:
        with server.engine.begin() as connection:
            append_game_list(connection, table_id, 1, games, datetime.now(UTC))
    end_as_an_opener_closed_it(PostgresTableTransactions(server.engine), table_id, ended_at, CLOSER_NAME)
    with server.engine.connect() as connection:
        closer = connection.execute(select(tables.c.closed_by_name).where(tables.c.id == table_id)).scalar_one()
    assert closer
    return table_id, closer


@pytest.fixture(scope="module")
def retained_table(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[RunningServer, str, str]]:
    """A Skat with the link of a table an opener closed before „Aufhören“ replaced the close, that has a game and ended
    longer ago than the days, as it stands after the start's sweep, and the name its closer had.
    """
    with skat_on_new_database(tmp_path_factory) as server:
        table_id, closer = close_a_table_an_opener_made(
            server,
            "retained-create-0001",
            (an_entry(),),
            datetime.now(UTC) - timedelta(days=DEFAULT_ENDED_TABLE_DAYS + 1),
        )

        server.restart(while_stopping=lambda: None)

        with server.engine.connect() as connection:
            assert (
                connection.execute(select(tables.c.closed_by_name).where(tables.c.id == table_id)).scalar_one() is None
            )
        yield server, f"{TABLE_PAGE_PREFIX}{table_id}", closer


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_old_link_of_a_closed_table_with_games_shows_it_closed_without_the_closers_name_once_the_days_are_up(
    open_person: Callable[..., Page],
    page_errors: list[str],
    retained_table: tuple[RunningServer, str, str],
    form_factor: dict[str, Any],
) -> None:
    server, path, closer = retained_table
    person = record_page_errors(open_person(username="anna", server=server, **form_factor), page_errors)

    person.goto(f"{server.base_url}{path}")

    expect(person.get_by_role("heading", name=text(SOURCE_LANGUAGE, "closed.seriesEnded"))).to_be_visible()
    expect(person.get_by_text(closer)).to_have_count(0)
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()


@pytest.fixture(scope="module")
def closed_without_games(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[RunningServer, str]]:
    """A Skat with the link of a table an opener closed before „Aufhören“ replaced the close, that finished no game."""
    with skat_on_new_database(tmp_path_factory) as server:
        table_id, _ = close_a_table_an_opener_made(server, "bare-create-0001", (), datetime.now(UTC))
        yield server, f"{TABLE_PAGE_PREFIX}{table_id}"


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_old_link_of_a_table_an_opener_closed_with_no_game_names_the_closer(
    open_person: Callable[..., Page],
    page_errors: list[str],
    closed_without_games: tuple[RunningServer, str],
    form_factor: dict[str, Any],
) -> None:
    server, path = closed_without_games
    person = record_page_errors(open_person(username="anna", server=server, **form_factor), page_errors)

    person.goto(f"{server.base_url}{path}")

    heading = text(SOURCE_LANGUAGE, "closed.closedBy", name=CLOSER_NAME)
    expect(person.get_by_role("heading", name=heading)).to_be_visible()
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()


GAME_SEATS = ((1, OccupantKind.PERSON), (2, OccupantKind.PERSON), (3, OccupantKind.AGENT))
SEAT_NAMES = ("Anna", "Ben", "Cleo")
AGENT_NAME = SEAT_NAMES[2]


@pytest.fixture(scope="module")
def closed_with_games(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[RunningServer, str, str]]:
    """A Skat with the link of a table an opener closed before „Aufhören“ replaced the close, after three games, one
    declared from each seat, the third seat held by an agent, and the name its closer had.
    """
    with skat_on_new_database(tmp_path_factory) as server:
        games = tuple(
            replace(an_entry(), declarer_seat=seat, seat_kinds=tuple(kind for _, kind in GAME_SEATS))
            for seat, _ in GAME_SEATS
        )
        table_id, closer = close_a_table_an_opener_made(server, "played-create-0001", games, datetime.now(UTC))
        yield server, f"{TABLE_PAGE_PREFIX}{table_id}", closer


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_old_link_of_a_closed_table_with_games_shows_the_standings_and_the_games_and_never_who_closed_it(
    open_person: Callable[..., Page],
    page_errors: list[str],
    closed_with_games: tuple[RunningServer, str, str],
    form_factor: dict[str, Any],
) -> None:
    server, path, closer = closed_with_games
    person = record_page_errors(open_person(username="anna", server=server, **form_factor), page_errors)

    person.goto(f"{server.base_url}{path}")

    expect(person.get_by_role("heading", name=text(SOURCE_LANGUAGE, "closed.seriesEnded"))).to_be_visible()
    expect(person.get_by_text(text(SOURCE_LANGUAGE, "table.seriesGames", count=len(GAME_SEATS)))).to_be_visible()
    expect(standings_of(person)).to_have_count(len(SEAT_NAMES))
    for name in SEAT_NAMES:
        rank = standings_of(person).filter(has_text=name)
        expect(rank).to_have_count(1)
        # The mark's text belongs to the design library's AiMark, which no catalog key names, so the test finds the
        # component instead of its words.
        expect(rank.locator(".ai-mark")).to_have_count(1 if name == AGENT_NAME else 0)
    expect(games_of(person)).to_have_count(len(GAME_SEATS))
    expect(person.get_by_text(closer)).to_have_count(0)
    expect(person.get_by_role("button", name=NEW_TABLE_BUTTON)).to_be_visible()


def test_a_game_of_the_closed_link_opens_its_sheet(
    open_person: Callable[..., Page], page_errors: list[str], closed_with_games: tuple[RunningServer, str, str]
) -> None:
    server, path, _ = closed_with_games
    person = record_page_errors(open_person(username="anna", server=server, **PHONE), page_errors)
    person.goto(f"{server.base_url}{path}")

    games_of(person).first.click()

    expect(person.get_by_role("group", name=text(SOURCE_LANGUAGE, "table.sheetTitle", number="3"))).to_be_visible()


def test_the_sheet_of_a_game_of_the_closed_link_closes_by_its_way_back_by_escape_and_by_a_tap_beside_it(
    open_person: Callable[..., Page], page_errors: list[str], closed_with_games: tuple[RunningServer, str, str]
) -> None:
    server, path, _ = closed_with_games
    person = record_page_errors(open_person(username="anna", server=server, **PHONE), page_errors)
    person.goto(f"{server.base_url}{path}")
    first_game = games_of(person).first
    sheet = game_list(person)

    first_game.click()
    person.get_by_role("button", name=SHEET_BACK).click()
    expect(sheet).not_to_be_visible()

    first_game.click()
    sheet.get_by_role("group", name=text(SOURCE_LANGUAGE, "table.sheetTitle", number="3")).click()
    expect(sheet).to_be_visible()
    person.mouse.click(*BESIDE_THE_PANEL)
    expect(sheet).not_to_be_visible()

    first_game.click()
    person.keyboard.press("Escape")
    expect(sheet).not_to_be_visible()
    assert page_errors == []


def test_a_list_of_the_closed_link_the_server_cannot_read_says_so(
    open_person: Callable[..., Page], page_errors: list[str], closed_with_games: tuple[RunningServer, str, str]
) -> None:
    server, path, _ = closed_with_games
    # The browser logs the refused read as a console error; that refusal is the point of this test.
    person = record_page_errors(open_person(username="anna", server=server, **PHONE), page_errors, console=False)
    person.route(
        f"**{TABLES_PATH}/*{TABLE_LIST_SUFFIX}",
        lambda route: route.fulfill(status=HTTPStatus.CONFLICT, content_type="application/json", body="{}"),
    )

    person.goto(f"{server.base_url}{path}")

    expect(person.get_by_role("alert")).to_have_text(text(SOURCE_LANGUAGE, "table.seriesListFailed"))
    expect(games_of(person)).to_have_count(0)
    assert page_errors == []


def test_a_new_table_opens_from_the_closed_link_with_games(
    open_person: Callable[..., Page], page_errors: list[str], closed_with_games: tuple[RunningServer, str, str]
) -> None:
    server, path, _ = closed_with_games
    person = record_page_errors(open_person(username="anna", server=server, **PHONE), page_errors)
    person.goto(f"{server.base_url}{path}")
    expect(games_of(person)).to_have_count(len(GAME_SEATS))

    click_new_table(person)

    expect(person.get_by_text(text(SOURCE_LANGUAGE, "table.waitingForPlayers"))).to_be_visible()
    assert urlsplit(person.url).path != path
    assert page_errors == []
