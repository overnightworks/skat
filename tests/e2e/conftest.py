import gc
import json
from typing import TYPE_CHECKING, Any, Unpack

import pytest
from playwright.sync_api import expect
from webauth.admission import AppRole
from webauth.ports import AccountKind

from skat.table.look_ids import DEFAULT_TABLE_STYLE
from skat.table.rules import NEXT_DEAL_PAUSE_SECONDS
from skat.web.presence_timers import PAUSE_SWEEP_EVERY_SECONDS
from skat.web.tables import TABLE_PAGE_PREFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE
from tests.e2e.support.audio import RECORDING_AUDIO_SCRIPT, playing_table
from tests.e2e.support.browser import record_page_errors, subject_of
from tests.e2e.support.browser_coverage import BrowserCoverage
from tests.e2e.support.call_frame import CALL_ORIGIN, serve_on_the_frame_site
from tests.e2e.support.deal_pause import HeldDealPause
from tests.e2e.support.declaring import DeclaringStaging, DeclaringTable
from tests.e2e.support.edge import BehindEdge, skat_behind_an_edge
from tests.e2e.support.failure_record import FailureRecord
from tests.e2e.support.hands import Staging, deal_playing_table
from tests.e2e.support.looks import Family, Look, show_on
from tests.e2e.support.people import PERSON_ADDRESS_BASE, person_address_offsets
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.server import (
    EMPTY_TABLE_SECONDS,
    ENDS_WITHIN_SECONDS,
    RunningServer,
    loopback_certificate,
    skat_on_new_database,
)
from tests.e2e.support.tables import wait_for_table_end
from tests.support.signed_in import SignedInMember, new_account, signed_in_member

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from playwright.sync_api import Browser, BrowserContext, Page, Request

    from skat.web.words import Language
    from tests.e2e.support.hands import PlayingTable

PAGE_NAVIGATED_AWAY = "net::ERR_ABORTED"
# What a page waits for a next deal at most: the pause, the sweep that finds it over, and a slow runner's margin.
EXPECTATION_MARGIN_SECONDS = 5
EXPECTATION_MILLISECONDS = (NEXT_DEAL_PAUSE_SECONDS + PAUSE_SWEEP_EVERY_SECONDS + EXPECTATION_MARGIN_SECONDS) * 1000


# Every module of this directory by its file name, with the regions its drive needs beyond the table shown and the turn
# at a seat, which every look serves. A new module names its regions here, or its collection fails.
FAMILY_OF_MODULE = {
    "test_agent_plays": frozenset({Family.SEATS, Family.TRICK, Family.KONTRA}),
    "test_agent_turn_state": frozenset({Family.CHAIRS, Family.SEATS, Family.AGENTS}),
    "test_call_bar": frozenset({Family.SEATS, Family.CALL_BAR}),
    "test_call_frame": frozenset(
        {
            Family.SEATS,
            Family.TRICK,
            Family.KONTRA,
            Family.EARLY_END,
            Family.CALL_PAGE,
            Family.FRAME,
            Family.PAGE_STATES,
            Family.AGENTS,
        }
    ),
    "test_call_greeting": frozenset({Family.SEATS, Family.CALL}),
    "test_call_mode_table": frozenset(
        {
            Family.SEATS,
            Family.AUCTION,
            Family.DECLARING,
            Family.HAND,
            Family.TRICK,
            Family.LAST_TRICK,
            Family.RESULT,
            Family.THROWN,
            Family.CALL_PAGE,
            Family.FRAME,
            Family.PAGE_STATES,
            Family.SETTINGS,
            Family.AGENTS,
        }
    ),
    "test_call_seats": frozenset(
        {Family.SEATS, Family.DEAL, Family.AUCTION, Family.CALL, Family.FRAME, Family.PAGE_STATES}
    ),
    "test_call_sign_in": frozenset({Family.CALL_PAGE, Family.FRAME, Family.PAGE_STATES}),
    "test_call_windows": frozenset({Family.CALL_WINDOWS, Family.CHAIRS, Family.AGENTS}),
    "test_calling_agents": frozenset({Family.SEATS, Family.HAND, Family.FRAME, Family.AGENTS}),
    "test_chair_hold": frozenset({Family.SEATS}),
    "test_chair_hold_between_games": frozenset({Family.SEATS, Family.RESULT}),
    "test_collection": frozenset(),
    "test_failure_record": frozenset({Family.SEATS}),
    "test_installable": frozenset({Family.SEATS}),
    "test_lobby": frozenset({Family.SEATS, Family.FRAME}),
    "test_lobby_during_outage": frozenset({Family.FRAME, Family.PAGE_STATES}),
    "test_my_tables": frozenset({Family.SEATS, Family.FRAME}),
    "test_render_languages": frozenset(
        {
            Family.SEATS,
            Family.AUCTION,
            Family.DECLARING,
            Family.HAND,
            Family.TRICK,
            Family.KONTRA,
            Family.RESULT,
            Family.FRAME,
            Family.PAGE_STATES,
        }
    ),
    "test_render_languages_off_table": frozenset({Family.OFF_TABLE}),
    "test_rule_set_choice": frozenset({Family.OFF_TABLE}),
    "test_seat_refusal": frozenset({Family.SEATS, Family.AGENTS, Family.FRAME}),
    "test_server_port": frozenset({Family.OFF_TABLE}),
    "test_shared_link": frozenset({Family.PAGE_STATES}),
    "test_sign_in": frozenset({Family.OFF_TABLE}),
    "test_sign_in_pages": frozenset({Family.OFF_TABLE}),
    "test_start_page": frozenset({Family.FRAME}),
    "test_table_abort": frozenset({Family.HAND, Family.EARLY_END, Family.FRAME}),
    "test_table_bid_reconnect": frozenset({Family.AUCTION, Family.PAGE_STATES}),
    "test_table_bid_jump": frozenset({Family.DEAL, Family.AUCTION, Family.HAND, Family.FRAME, Family.JUMP_AHEAD}),
    "test_table_bid_chips": frozenset({Family.AUCTION, Family.BID_CHIPS}),
    "test_table_bid_scale": frozenset({Family.AUCTION}),
    "test_table_bidding": frozenset({Family.DEAL, Family.AUCTION, Family.HAND, Family.FRAME}),
    "test_table_bock": frozenset({Family.HAND, Family.KONTRA, Family.RESULT, Family.SERIES}),
    "test_table_card_ahead": frozenset({Family.DEAL, Family.HAND, Family.TRICK, Family.CARD_AHEAD}),
    "test_table_card_lands": frozenset({Family.HAND, Family.TRICK}),
    "test_table_card_sound": frozenset({Family.HAND, Family.TRICK}),
    "test_table_cards": frozenset({Family.SEATS, Family.DEAL, Family.HAND}),
    "test_table_chair_moves": frozenset({Family.SEATS, Family.FRAME}),
    "test_table_chairs": frozenset({Family.CHAIRS}),
    "test_table_closed": frozenset(
        {Family.SEATS, Family.HAND, Family.SERIES, Family.SERIES_END, Family.FRAME, Family.PAGE_STATES}
    ),
    "test_table_closed_face": frozenset({Family.SEATS, Family.FRAME, Family.PAGE_STATES}),
    "test_table_coasters": frozenset({Family.SEATS, Family.FRAME, Family.RESULT, Family.SERIES, Family.REACTIONS}),
    "test_table_deal_marks": frozenset({Family.SEATS, Family.AUCTION, Family.DEAL, Family.FRAME}),
    "test_table_deal_moment": frozenset({Family.CHAIRS, Family.AUCTION, Family.DEAL, Family.HAND}),
    "test_table_decision": frozenset({Family.DEAL, Family.AUCTION, Family.DECISION, Family.HAND}),
    "test_table_declaring": frozenset(
        {Family.DEAL, Family.AUCTION, Family.DECISION, Family.DECLARING, Family.HAND, Family.RESULT}
    ),
    "test_table_declaring_rungs": frozenset(
        {Family.DEAL, Family.AUCTION, Family.DECISION, Family.RUNGS, Family.HAND, Family.RESULT}
    ),
    "test_table_durchmarsch": frozenset({Family.RESULT, Family.SERIES}),
    "test_table_end": frozenset({Family.PAGE_STATES}),
    # Chairs make the module lampe-only: today's surface has no keys on a free chair for a seated person.
    "test_table_free_chair_keys": frozenset({Family.CHAIRS, Family.SEATS, Family.AGENTS}),
    "test_table_game_row": frozenset(
        {Family.DEAL, Family.AUCTION, Family.DECISION, Family.GAME_ROW, Family.HAND, Family.RESULT}
    ),
    "test_table_game_sheet": frozenset({Family.RESULT, Family.SERIES}),
    "test_table_give_up": frozenset({Family.HAND, Family.TRICK, Family.EARLY_END, Family.RESULT, Family.FRAME}),
    "test_table_give_up_refusal": frozenset(
        {Family.HAND, Family.TRICK, Family.EARLY_END, Family.RESULT, Family.SERIES, Family.FRAME}
    ),
    "test_table_hand": frozenset({Family.HAND}),
    "test_table_home": frozenset({Family.HAND, Family.FRAME, Family.PAGE_STATES}),
    "test_table_kontra": frozenset({Family.HAND, Family.TRICK, Family.KONTRA, Family.FRAME}),
    "test_table_kontra_first": frozenset({Family.DEAL, Family.HAND, Family.KONTRA}),
    "test_table_kontra_keys": frozenset({Family.KONTRA, Family.FRAME}),
    # Chairs make the module lampe-only: the key's pulse is the new look's.
    "test_table_kontra_pulse": frozenset({Family.CHAIRS, Family.KONTRA}),
    "test_table_kontra_result": frozenset({Family.KONTRA, Family.RESULT}),
    "test_table_kontra_stamp": frozenset({Family.HAND, Family.KONTRA, Family.REACTIONS}),
    # The stamp that leaves the felt is today's moment, so the module goes with today's surface.
    "test_table_kontra_stamp_leaves": frozenset({Family.HAND, Family.KONTRA, Family.STAMP_LEAVES}),
    # Chairs make the module lampe-only: it proves what lampe draws before the regions of the modules it folds into.
    "test_table_lampe_hand": frozenset({Family.CHAIRS, Family.HAND, Family.KONTRA, Family.LAST_TRICK}),
    # Chairs make the module lampe-only: the header summary is the new look's.
    "test_table_lampe_refusal": frozenset({Family.CHAIRS, Family.HAND, Family.TRICK, Family.EARLY_END}),
    # Chairs make the module lampe-only: the layouts are the new look's.
    "test_table_lampe_layouts": frozenset(
        {Family.CHAIRS, Family.AUCTION, Family.DECISION, Family.GAME_ROW, Family.HAND, Family.RESULT, Family.SERIES}
    ),
    "test_table_last_trick": frozenset({Family.DEAL, Family.HAND, Family.TRICK, Family.LAST_TRICK, Family.RESULT}),
    # Chairs make the module lampe-only: the switch is drawn on the new look's result card alone.
    "test_table_always_continue": frozenset({Family.CHAIRS, Family.HAND, Family.RESULT}),
    "test_table_locked_chair": frozenset({Family.SEATS}),
    "test_table_new_look_switch": frozenset({Family.CHAIRS}),
    "test_table_nudge": frozenset({Family.REACTIONS}),
    "test_table_objects": frozenset({Family.STYLE, Family.FRAME, Family.SETTINGS}),
    "test_table_open_chair": frozenset(
        {Family.SEATS, Family.AUCTION, Family.DECLARING, Family.HAND, Family.FRAME, Family.AGENTS}
    ),
    "test_table_open_play": frozenset(
        {Family.HAND, Family.TRICK, Family.EARLY_END, Family.RESULT, Family.FRAME, Family.PAGE_STATES}
    ),
    "test_table_ouvert": frozenset({Family.DECLARING, Family.HAND, Family.TRICK, Family.EARLY_END, Family.RESULT}),
    "test_table_playing": frozenset({Family.FRAME, Family.HAND, Family.TRICK}),
    "test_table_push_switch": frozenset({Family.FRAME, Family.SEATS, Family.SETTINGS}),
    "test_table_ramsch_push": frozenset({Family.DEAL, Family.PUSH, Family.HAND, Family.RESULT, Family.FRAME}),
    "test_table_ramsch_result": frozenset({Family.SEATS, Family.RESULT}),
    "test_table_ramsch_stage": frozenset({Family.AUCTION, Family.PUSH, Family.TRICK, Family.FRAME}),
    "test_table_ramsch_thinks": frozenset({Family.AUCTION, Family.PUSH, Family.FRAME, Family.THINKS_CHIP}),
    "test_table_reactions": frozenset({Family.THROWN, Family.FRAME, Family.SETTINGS}),
    "test_table_reckoning": frozenset({Family.RESULT}),
    "test_table_resign_in": frozenset({Family.FRAME, Family.PAGE_STATES}),
    "test_table_restart": frozenset({Family.HAND, Family.TRICK, Family.PAGE_STATES}),
    # Its reads of today's result card keep the module on today's surface until they are routed or go with it.
    "test_table_result": frozenset(
        {
            Family.SEATS,
            Family.HAND,
            Family.TRICK,
            Family.RESULT,
            Family.REACTIONS,
            Family.TODAYS_RESULT_CARD,
            Family.FRAME,
            Family.AGENTS,
        }
    ),
    "test_table_result_count": frozenset({Family.RESULT}),
    # Chairs make the module lampe-only: the course in the result card is the new look's.
    "test_table_result_course": frozenset({Family.CHAIRS, Family.RESULT, Family.SERIES}),
    "test_table_rules": frozenset({Family.FRAME, Family.RULE_CHIPS}),
    "test_table_running_points": frozenset({Family.HAND, Family.TRICK}),
    "test_table_seats": frozenset({Family.SEATS}),
    "test_table_series": frozenset(
        {Family.SEATS, Family.RESULT, Family.SERIES, Family.SERIES_END, Family.EARLY_END, Family.FRAME}
    ),
    "test_table_series_newest_first": frozenset({Family.SERIES, Family.NEWEST_FIRST}),
    "test_table_series_settings": frozenset({Family.RESULT, Family.SERIES, Family.SERIES_END}),
    "test_table_shorten": frozenset(
        {Family.HAND, Family.TRICK, Family.EARLY_END, Family.RESULT, Family.FRAME, Family.PAGE_STATES}
    ),
    # Chairs make the module lampe-only: the Skatblock is the new look's list; what both looks share of the list is in
    # `test_table_game_sheet` and `test_table_series`.
    "test_table_skatblock": frozenset({Family.CHAIRS, Family.RESULT, Family.SERIES}),
    "test_table_skat_tag": frozenset({Family.DEAL, Family.AUCTION, Family.DECLARING, Family.HAND, Family.SKAT_TAG}),
    "test_table_sound_settings": frozenset({Family.HAND, Family.TRICK, Family.FRAME, Family.SETTINGS}),
    "test_table_stand_key_arms": frozenset({Family.SEATS}),
    "test_table_stand_mid_hand": frozenset({Family.SEATS, Family.HAND, Family.FRAME, Family.PAGE_STATES}),
    "test_table_stream_alive": frozenset({Family.PAGE_STATES}),
    "test_table_style": frozenset({Family.HAND, Family.FRAME, Family.STYLE}),
    "test_table_turn_cue": frozenset({Family.HAND}),
    "test_table_voice": frozenset({Family.KONTRA, Family.FRAME, Family.SETTINGS}),
    "test_table_watch": frozenset({Family.FRAME, Family.PAGE_STATES}),
    "test_tables": frozenset({Family.SEATS, Family.FRAME, Family.PAGE_STATES}),
    "test_web_push": frozenset({Family.OFF_TABLE}),
}

# The regions each look draws. Today's surface gives a chair no name and chooses no card ahead, which ends when it goes,
# and no look draws a module off the table. Lampe's reactions are the chairs' coasters, the nudge's bell and cowbell and
# the slam of the Kontra and Re stamp.
FAMILIES_ON = {
    Look.TODAY: frozenset(Family)
    - {
        Family.CHAIRS,
        Family.OFF_TABLE,
        Family.GAME_ROW,
        Family.CARD_AHEAD,
        Family.JUMP_AHEAD,
        Family.SKAT_TAG,
        Family.CALL_WINDOWS,
    },
    Look.LAMPE: frozenset(
        {
            Family.AGENTS,
            Family.CALL,
            Family.CALL_PAGE,
            Family.CALL_WINDOWS,
            Family.CHAIRS,
            Family.SEATS,
            Family.HAND,
            Family.TRICK,
            Family.LAST_TRICK,
            Family.FRAME,
            Family.AUCTION,
            Family.DEAL,
            Family.DECISION,
            Family.DECLARING,
            Family.GAME_ROW,
            Family.RESULT,
            Family.SERIES,
            Family.SERIES_END,
            Family.PAGE_STATES,
            Family.KONTRA,
            Family.EARLY_END,
            Family.CARD_AHEAD,
            Family.JUMP_AHEAD,
            Family.SKAT_TAG,
            Family.PUSH,
            Family.SETTINGS,
            Family.THROWN,
            Family.REACTIONS,
        }
    ),
}


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    """A test whose pages show a table runs once per look that draws every region its module needs."""
    module = metafunc.module.__name__.rpartition(".")[2]
    if module not in FAMILY_OF_MODULE:
        message = f"tests/e2e/{module}.py has no regions: name them in FAMILY_OF_MODULE"
        raise pytest.UsageError(message)
    looks = [look for look in Look if FAMILY_OF_MODULE[module] <= FAMILIES_ON[look]]
    if looks and "look" in metafunc.fixturenames:
        metafunc.parametrize("look", looks, ids=[look.value for look in looks])


def pytest_itemcollected(item: pytest.Item) -> None:
    """A test of this directory carries the `e2e` mark, which selects the browser tests."""
    if item.get_closest_marker("e2e") is None:
        message = f"{item.path.name} has no e2e mark: set `pytestmark = pytest.mark.e2e` in it"
        raise pytest.UsageError(message)


@pytest.fixture(scope="session")
def garbage_collection_held_back() -> Iterator[None]:
    """The interpreter collects cyclic garbage only between tests, never while one waits.

    The server runs as a thread of this process, and a collection holds the interpreter for 0.4 to 2.4 s while the
    Playwright client's objects are on the heap, so a request that arrives meanwhile is answered that much later and a
    short wait of a test runs out.
    """
    gc.disable()
    yield
    gc.enable()
    gc.unfreeze()


@pytest.fixture(scope="module", autouse=True)
def frozen_objects_released_after_the_module(garbage_collection_held_back: None) -> Iterator[None]:
    """The objects frozen for a module's tests, its servers among them, are collected by the next module's test."""
    yield
    gc.unfreeze()


@pytest.fixture(autouse=True)
def garbage_collected_before_the_test(garbage_collection_held_back: None) -> None:
    """Collects what the last test left, then moves the survivors, which the session keeps, out of later collections."""
    gc.collect()
    gc.freeze()


@pytest.fixture(scope="session", autouse=True)
def expectations_that_outlast_a_next_deal() -> None:
    """A page shows the next deal once its pause is over and a sweep has found it, later than Playwright's default
    wait for an expectation.
    """
    expect.set_options(timeout=EXPECTATION_MILLISECONDS)


@pytest.fixture(scope="session", autouse=True)
def node_trusts_the_test_authority(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Playwright's own requests, as `route.fetch` sends them, go out from its Node driver, which reads the authorities
    it trusts beyond its own from the environment once, at its start before any browser.
    """
    authority = loopback_certificate().write_authority(tmp_path_factory.mktemp("authority"))
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("NODE_EXTRA_CA_CERTS", str(authority))
        yield


@pytest.fixture(scope="session")
def deal_pause_scheduler() -> HeldDealPause:
    return HeldDealPause()


@pytest.fixture(scope="session")
def shared_server(
    tmp_path_factory: pytest.TempPathFactory, deal_pause_scheduler: HeldDealPause
) -> Iterator[RunningServer]:
    """Skat on a free loopback port over a database of its own, its issuer a fake."""
    with skat_on_new_database(tmp_path_factory, chair_scheduler=deal_pause_scheduler) as server:
        yield server


@pytest.fixture(scope="module")
def e2e_server(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """The Skat a module's tests run against: the session's shared one, or, where the module carries a `skat_server`
    marker, one of the module's own that its keywords set, standing behind the edge when they say `edge=True`.
    """
    marker = request.node.get_closest_marker("skat_server")
    if marker is None:
        yield request.getfixturevalue("shared_server")
    elif marker.kwargs.get("edge"):
        yield request.getfixturevalue("behind_edge").server
    else:
        with skat_on_new_database(tmp_path_factory, **marker.kwargs) as server:
            yield server


@pytest.fixture(scope="module")
def behind_edge(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[BehindEdge]:
    """The module's Skat behind an edge stand-in, which takes no settings of its own."""
    assert request.node.get_closest_marker("skat_server").kwargs == {"edge": True}
    with skat_behind_an_edge(tmp_path_factory) as behind:
        yield behind


@pytest.fixture(scope="module")
def framing_server(e2e_server: RunningServer, tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """A server with the call app's origin set, where a seated person has the Anruf key."""
    yield from serve_on_the_frame_site(e2e_server, tmp_path_factory.mktemp("framing"), call_origin=CALL_ORIGIN)


@pytest.fixture(scope="module")
def empty_table_server(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """A Skat of the module's own whose empty tables end after a wait short enough to wait out."""
    with skat_on_new_database(tmp_path_factory, empty_table_seconds=EMPTY_TABLE_SECONDS) as server:
        yield server


@pytest.fixture(scope="module")
def ended_table_path(empty_table_server: RunningServer) -> str:
    """The link of a table nobody ever watched, which ended after the wait."""
    member = signed_in_member(empty_table_server.stores, empty_table_server.config)
    body = {"command_id": "ended-create-0001", "series_length": 36}
    created = json.loads(RawSession(empty_table_server, member).post(TABLES_PATH, body))
    wait_for_table_end(empty_table_server, created["id"], ENDS_WITHIN_SECONDS)
    return f"{TABLE_PAGE_PREFIX}{created['id']}"


@pytest.fixture
def held_deal_pause(deal_pause_scheduler: HeldDealPause) -> Iterator[HeldDealPause]:
    """The pause before a table's next deal stays pending until the test releases it, or until the test ends."""
    deal_pause_scheduler.hold()
    yield deal_pause_scheduler
    deal_pause_scheduler.release()


@pytest.fixture(scope="session")
def base_url() -> None:
    # Every test opens its server's absolute address, so no session-wide address ties the browser to one server.
    return None


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args: dict[str, Any]) -> dict[str, Any]:
    # Chromium trusts an authority only from the system's store, so it trusts the test certificate by its public key.
    # A page that Playwright answers itself has no address, so Chromium counts it public and blocks its requests
    # to Skat on loopback; the framing tests serve their call page that way.
    return {
        **browser_type_launch_args,
        "args": [
            f"--ignore-certificate-errors-spki-list={loopback_certificate().public_key_hash()}",
            "--disable-features=LocalNetworkAccessChecks",
        ],
    }


PAGE_TIMELINE_SECTION = "page timeline"
TIMELINE_PRINTED = pytest.StashKey[bool]()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> Iterator[None]:
    """A test that fails while its pages run, in the test or in a fixture's teardown, carries the timeline of its
    pages, so the CI log shows more than the assertion; a failed call and a failed teardown print it once.
    """
    report = yield
    record = getattr(item, "funcargs", {}).get("failure_record")
    if (
        report.when in ("call", "teardown")
        and report.failed
        and isinstance(record, FailureRecord)
        and TIMELINE_PRINTED not in item.stash
    ):
        item.stash[TIMELINE_PRINTED] = True
        report.sections.append((f"Captured {PAGE_TIMELINE_SECTION}", record.render()))
    return report


@pytest.fixture
def failure_record() -> FailureRecord:
    """The timeline of every page this test opens through `open_person`."""
    return FailureRecord()


@pytest.fixture
def seeded_members() -> dict[Page, SignedInMember]:
    return {}


@pytest.fixture
def member_of(seeded_members: dict[Page, SignedInMember]) -> Callable[[Page], SignedInMember]:
    return seeded_members.__getitem__


@pytest.fixture
def expected_request_failures() -> list[str]:
    """URL prefixes of requests a test breaks on purpose; it appends them before the request is made."""
    return []


@pytest.fixture
def browser_coverage() -> BrowserCoverage:
    """The one collector of this test; with collection off it routes nothing and records nothing."""
    return BrowserCoverage.from_environment()


@pytest.fixture
def framing_issuer_reusing_refresh_tokens(framing_server: RunningServer) -> Iterator[None]:
    # The realm lets a refresh token be used again, so overlapping reads of one session both succeed.
    framing_server.issuer.revoke_refresh_tokens = False
    yield
    framing_server.issuer.revoke_refresh_tokens = True


@pytest.fixture
def realm_reusing_refresh_tokens(e2e_server: RunningServer) -> Iterator[None]:
    # The realm lets a refresh token be used again, so overlapping reads of one session both succeed.
    e2e_server.issuer.revoke_refresh_tokens = False
    yield
    e2e_server.issuer.revoke_refresh_tokens = True


def sign_in(
    context: BrowserContext, server: RunningServer, username: str | None, groups: tuple[str, ...] | None
) -> SignedInMember:
    if username is None:
        account = new_account(server.stores)
    else:
        # A person who signs in again, in this test or in an earlier one, is the account the database already holds.
        with server.stores.transaction() as entry:
            account = entry.accounts.get(subject_of(username)) or entry.accounts.create_for_subject(
                subject_of(username), username, role=AppRole.USER, kind=AccountKind.PERSON
            )
    # With `groups` the session holds a refresh token and the issuer reports them as the person's groups.
    refresh_token = None if groups is None else server.issuer.refresh_token_for(account.id)
    if groups is not None:
        server.issuer.subject_claims[account.id]["groups"] = list(groups)
    member = signed_in_member(server.stores, server.config, account=account, refresh_token=refresh_token)
    context.add_cookies(member.session.browser_cookies(server.host))
    return member


@pytest.fixture
def look() -> Look:
    """The surface a test's pages show the table on; a module off the table opens none."""
    return Look.TODAY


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


def close_after_routes_finish(contexts: list[BrowserContext]) -> None:
    """A route handler still fetching when a context closes makes the plugin's trace stop raise, whether or not a trace
    is kept; unrouting waits for the running handlers first.
    """
    for context in contexts:
        for page in context.pages:
            page.unroute_all(behavior="ignoreErrors")
        context.close()


@pytest.fixture
def open_person(
    new_context: Callable[..., BrowserContext],
    e2e_server: RunningServer,
    look: Look,
    seeded_members: dict[Page, SignedInMember],
    expected_request_failures: list[str],
    browser_coverage: BrowserCoverage,
    failure_record: FailureRecord,
) -> Iterator[Callable[..., Page]]:
    contexts: list[BrowserContext] = []
    failed_requests: list[str] = []

    def note_failed_request(request: Request) -> None:
        if request.failure != PAGE_NAVIGATED_AWAY and not request.url.startswith(tuple(expected_request_failures)):
            failed_requests.append(f"{request.url}: {request.failure}")

    def open_page(
        *,
        signed_in: bool = True,
        username: str | None = None,
        server: RunningServer = e2e_server,
        groups: tuple[str, ...] | None = None,
        look: Look = look,
        **device_options: Any,
    ) -> Page:
        person_number = next(person_address_offsets)
        person_address = PERSON_ADDRESS_BASE + person_number
        # The plugin's factory traces the context where `--tracing` asks for it; only there does a failing test
        # leave its trace in the output directory.
        # A measured card is not in motion: a test that needs motion names "no-preference" itself.
        # Every context asks for the source language unless a test names another, so the suite stays in it when a
        # further catalog lands; the factory merges the session's context arguments, so the locale lives here.
        context = new_context(
            **{
                "locale": SOURCE_LANGUAGE,
                "reduced_motion": "reduce",
                "extra_http_headers": {"X-Forwarded-For": str(person_address)},
                **device_options,
            }
        )
        contexts.append(context)
        context.add_init_script(path=RECORDING_AUDIO_SCRIPT)
        show_on(context, look)
        browser_coverage.watch(context)
        context.on("requestfailed", note_failed_request)
        page = context.new_page()
        failure_record.watch(page, username or f"person-{person_number}")
        if signed_in:
            seeded_members[page] = sign_in(context, server, username, groups)
        return page

    yield open_page
    browser_coverage.write()
    close_after_routes_finish(contexts)
    assert failed_requests == []


@pytest.fixture
def account_name(look: Look) -> Callable[[str], str]:
    """The name an account of this test signs in under on this look.

    An account keeps the tables of every test that signed in as it, so a test that lists them names its people apart on
    each look it runs on.
    """
    return lambda name: name if look is Look.TODAY else f"{name}{look.value.title()}"


@pytest.fixture
def page_errors() -> Iterator[list[str]]:
    errors: list[str] = []
    yield errors
    assert errors == []


@pytest.fixture
def deal_a_declaring_table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> Callable[..., DeclaringTable]:
    def deal(form_factor: dict[str, Any], **staging: Unpack[DeclaringStaging]) -> DeclaringTable:
        return DeclaringTable(open_person, e2e_server, member_of, page_errors, form_factor, **staging)

    return deal


@pytest.fixture
def deal_a_game(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> Callable[..., PlayingTable]:
    """A declared game before its first card, with the failure of a refused tap kept out of the console check."""

    def deal(form_factor: dict[str, Any], **staging: Unpack[Staging]) -> PlayingTable:
        return deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor, **staging)

    return deal


@pytest.fixture
def table_style() -> str:
    """The look a test's table is dealt in; a test that proves a scene in every style parametrizes it with `STYLES`."""
    return DEFAULT_TABLE_STYLE


@pytest.fixture
def table(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> PlayingTable:
    """Three people at a table in the play of a Kreuz game, a watcher beside them."""
    return playing_table(open_person, e2e_server, member_of, page_errors)
