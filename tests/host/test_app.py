import asyncio
import signal
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from tandem.testing import FakeWakeBus
from webauth.config import WebAuthConfig, installed_web_auth_config
from webauth.dependencies import session_id_from_request

from skat.host.app import Clocks, create_app, end_with_sigterm
from skat.table.records import Actor, CreateTable, EndReason, SitDown, TableId
from skat.table.service import TableService
from skat.web.constants import ACCOUNT_PATH, AUTH_CALLBACK_PATH, AUTH_START_PATH, HEALTH_LIVE_PATH, HOME_PATH
from skat.web.paused import PAUSED_TABLES_PATH
from skat.web.presence_timers import HOLD_SWEEP_EVERY_SECONDS
from skat.web.secret_files import StartRefusedError
from skat.web.tables import TABLE_PAGE_PREFIX, TABLES_PATH
from tests.support.attendance import streaming
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import FakeTableStore, in_memory_tables
from tests.support.idle_presence import DeadChanges, IdleScheduler
from tests.support.in_memory_lease_record import InMemoryAgentPlace
from tests.support.in_memory_leases import InMemoryLeases
from tests.support.in_memory_stores import in_memory_stores, single_pod
from tests.support.log_lines import lines_of, logged
from tests.support.page_build import (
    CALL_PAGE_SCRIPT_HASHES,
    FIXTURE_DIRECTORY,
    FIXTURE_SCRIPT_HASH,
    SIGN_IN_STYLESHEET,
)
from tests.support.sign_in_settings import LOGIN_GROUP, TEST_PUBLIC_ORIGIN
from tests.support.signed_in import cookie_header, seed_member
from tests.support.skat_issuer import SkatIssuer, discovery_calls
from tests.web.support.skat import FakeTime

if TYPE_CHECKING:
    from skat.web.settings import ServerSettings

# What a loaded runner may take to run the scheduled note.
NOTED_WITHIN_SECONDS = 10
OPENER = Actor(account_id="account-anna", display_name="Anna")
VISITOR = Actor(account_id="account-ben", display_name="Ben")
THIRD = Actor(account_id="account-cleo", display_name="Cleo")


def signed_in_client(settings: ServerSettings) -> TestClient:
    stores = in_memory_stores()
    app = create_app(
        settings,
        issuer_calls=discovery_calls(),
        page_build=FIXTURE_DIRECTORY,
        tables=in_memory_tables(),
        rule_sets=in_memory_rule_sets(),
        stores=stores,
        **single_pod(),
    )
    member = seed_member(stores, installed_web_auth_config(app))
    headers = {"cookie": cookie_header(member.set_cookie_headers)}
    return TestClient(app, base_url=TEST_PUBLIC_ORIGIN, headers=headers, follow_redirects=False)


def sign_in_through_issuer(browser: TestClient, issuer: SkatIssuer) -> None:
    start = browser.get(AUTH_START_PATH)
    query = issuer.authorize(
        start.headers["location"], subject="subject", claims=issuer.sign_in_claims("alice", [LOGIN_GROUP])
    )
    browser.get(f"{AUTH_CALLBACK_PATH}?{query}")


def directives(response) -> dict[str, str]:
    policy = response.headers["content-security-policy"]
    return dict(directive.strip().partition(" ")[::2] for directive in policy.split(";") if directive.strip())


class FreeingSignal(TableService):
    """A table service that tells when a chair was freed."""

    def __init__(self, store: FakeTableStore) -> None:
        super().__init__(store)
        self.chair_freed = threading.Event()

    def server_steps(self):
        steps = super().server_steps()
        free_held_chair = steps.free_held_chair

        def telling_free_held_chair(table_id, account_id, absent):
            freed = free_held_chair(table_id, account_id, absent)
            if freed:
                self.chair_freed.set()
            return freed

        steps.free_held_chair = telling_free_held_chair
        return steps


class EndingSignal(TableService):
    """A table service that tells when a table was ended, and can hold an end inside its transaction."""

    def __init__(self, store: FakeTableStore) -> None:
        super().__init__(store)
        self.table_ended = threading.Event()
        self.end_checked = threading.Event()
        self.end_entered = threading.Event()
        self.release_end = threading.Event()

    def server_steps(self):
        steps = super().server_steps()
        end_empty_table = steps.end_empty_table

        def telling_end_empty_table(table_id, connected_accounts, empty_seconds):
            @contextmanager
            def held_inside_the_end():
                with connected_accounts as connected:
                    self.end_entered.set()
                    assert self.release_end.wait(timeout=10)
                    yield connected

            ended = end_empty_table(table_id, held_inside_the_end(), empty_seconds)
            if ended:
                self.table_ended.set()
            self.end_checked.set()
            return ended

        steps.end_empty_table = telling_end_empty_table
        return steps


class TestCreateApp:
    def test_an_unknown_address_asked_as_a_page_answers_the_shell_with_404(self, sign_in_settings):
        client = signed_in_client(sign_in_settings().settings)

        response = client.get("/no-such-page", headers={"Accept": "text/html"})

        assert response.status_code == 404
        assert response.content == client.get(HOME_PATH, headers={"Accept": "text/html"}).content

    def test_a_hold_that_fell_due_while_no_server_ran_frees_the_chair_once_the_server_starts(self, sign_in_settings):
        time = FakeTime()
        store = FakeTableStore(clock=time.moment)
        tables = FreeingSignal(store)
        table_id = tables.create(OPENER, CreateTable(command_id="command-open")).id
        tables.sit(VISITOR, SitDown("command-sit", table_id, 2), streaming())
        store.holds[table_id, VISITOR.account_id] = time.moment() - timedelta(seconds=1)
        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            **single_pod(),
        )

        with TestClient(app) as client:
            client.portal.call(time.advance, HOLD_SWEEP_EVERY_SECONDS)
            assert tables.chair_freed.is_set()

        assert [chair.occupant is None for chair in store.tables[table_id].chairs] == [False, True, True]

    def test_the_server_start_holds_no_chair(self, sign_in_settings):
        time = FakeTime()
        store = FakeTableStore(clock=time.moment)
        tables = TableService(store)
        table_id = tables.create(OPENER, CreateTable(command_id="command-open")).id
        settings = sign_in_settings().settings
        app = create_app(
            settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            **single_pod(),
        )

        with TestClient(app) as client:
            client.portal.call(time.advance, settings.chair_hold_seconds + HOLD_SWEEP_EVERY_SECONDS)

        assert store.holds == {}
        assert store.tables[table_id].chairs[0].occupant is not None

    def test_a_table_nobody_connects_to_ends_at_the_first_sweep_after_its_wait(self, sign_in_settings):
        time = FakeTime()
        tables = EndingSignal(FakeTableStore(clock=time.moment))
        tables.release_end.set()
        opened = tables.create(OPENER, CreateTable(command_id="command-open"))
        settings = sign_in_settings(empty_table_seconds=1).settings
        app = create_app(
            settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            **single_pod(),
        )

        with TestClient(app) as client:
            assert tables.table_ended.is_set() is False
            client.portal.call(time.advance, HOLD_SWEEP_EVERY_SECONDS)
            assert tables.table_ended.is_set()

        assert tables.view(OPENER, opened.id, streaming()).ended.empty_seconds == 1

    def test_a_table_past_its_wait_while_no_server_ran_ends_at_the_first_sweep_once_the_server_starts(
        self, sign_in_settings
    ):
        time = FakeTime()
        store = FakeTableStore(clock=time.moment)
        tables = TableService(store)
        opened = tables.create(OPENER, CreateTable(command_id="command-open"))
        store.empty_since_by_table[opened.id] = time.moment() - timedelta(days=1)
        settings = sign_in_settings(empty_table_seconds=1800).settings
        stores = in_memory_stores()
        app = create_app(
            settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            stores=stores,
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            **single_pod(),
        )
        member = seed_member(stores, installed_web_auth_config(app))
        headers = {"cookie": cookie_header(member.set_cookie_headers), "accept": "application/json"}

        with TestClient(app, base_url=TEST_PUBLIC_ORIGIN, headers=headers) as client:
            client.portal.call(time.advance, HOLD_SWEEP_EVERY_SECONDS)
            answer = client.get(f"{TABLES_PATH}/{opened.id}")

        assert answer.json()["ended"] == {
            "reason": EndReason.EMPTY,
            "empty_seconds": 1800,
            "unplayed_days": None,
            "closed_by_name": None,
            "standings": None,
            "game_count": None,
        }

    def test_the_paused_table_days_setting_decides_the_end_a_paused_entry_names(self, sign_in_settings):
        dealt_at = datetime(2026, 11, 1, 12, tzinfo=UTC)
        tables = TableService(FakeTableStore(), now=lambda: dealt_at)
        stores = in_memory_stores()
        settings = sign_in_settings(paused_table_days=7).settings
        app = create_app(
            settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            stores=stores,
            chair_scheduler=IdleScheduler(),
            **single_pod(),
        )
        member = seed_member(stores, installed_web_auth_config(app))
        opened = tables.create(Actor(member.account.id, "Anna"), CreateTable(command_id="command-open"))
        for seat, person in ((2, VISITOR), (3, THIRD)):
            tables.sit(person, SitDown(f"command-{seat}", opened.id, seat), streaming())
        headers = {"cookie": cookie_header(member.set_cookie_headers), "accept": "application/json"}

        with TestClient(app, base_url=TEST_PUBLIC_ORIGIN, headers=headers) as client:
            answer = client.get(PAUSED_TABLES_PATH)

        (entry,) = answer.json()["tables"]
        assert entry["ends_at"] == (dealt_at + timedelta(days=7)).isoformat().replace("+00:00", "Z")

    def test_a_store_failure_when_the_server_starts_fails_the_start(self, sign_in_settings):
        class Unreadable(FakeTableStore):
            def live_end_asks(self):
                raise ConnectionError

        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=TableService(Unreadable()),
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            **single_pod(),
        )

        with pytest.raises(ConnectionError), TestClient(app):
            pass

    def test_a_pod_whose_lapse_serving_fails_logs_it_and_keeps_serving(self, sign_in_settings, capsys):
        leases = InMemoryLeases()
        leases.serving_fails = [RuntimeError("the lapse loop is broken")]
        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            **single_pod(stream_leases=leases),
        )

        with logged(capsys) as lines, TestClient(app):
            pass

        assert [line["error_type"] for line in lines_of(lines, "stream_lapses.stopped")] == ["RuntimeError"]

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    def test_a_pod_whose_resource_changes_are_dead_answers_the_liveness_probe_with_503(self, sign_in_settings, method):
        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            resource_changes=DeadChanges,
            **single_pod(),
        )

        with TestClient(app) as client:
            assert client.request(method, HEALTH_LIVE_PATH).status_code == 503

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    def test_a_pod_whose_lapse_service_ended_answers_the_liveness_probe_with_503(self, sign_in_settings, method):
        class LapseServiceEnds(InMemoryAgentPlace):
            async def serve_lapses(self, handle):
                raise RuntimeError("the lapse service ends")

        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            **single_pod(place_store=LapseServiceEnds()),
        )

        with TestClient(app) as client:
            assert client.request(method, HEALTH_LIVE_PATH).status_code == 503

    def test_the_lapses_of_agents_leases_stop_being_served_before_the_presence_stops(self, sign_in_settings):
        order = []

        class ServingPlace(InMemoryAgentPlace):
            async def serve_lapses(self, handle):
                try:
                    await super().serve_lapses(handle)
                finally:
                    order.append("the lapses stopped")

        class StoppingScheduler(IdleScheduler):
            """The presence's scheduler, whose timers the presence cancels as it stops."""

            def cancel_all(self):
                order.append("the presence stopped")

        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            chair_scheduler=StoppingScheduler(),
            **single_pod(place_store=ServingPlace()),
        )

        with TestClient(app):
            pass

        assert order == ["the lapses stopped", "the presence stopped"]

    def test_every_resync_of_the_wake_channel_notes_the_undealt_tables_without_a_wait(self, sign_in_settings):
        time = FakeTime()
        store = FakeTableStore(clock=time.moment)
        table_id = TableId(TableService(store).create(OPENER, CreateTable(command_id="command-open")).id)
        store.clear_empty_since(table_id)
        channel = FakeWakeBus().pod()
        app = create_app(
            sign_in_settings().settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=TableService(store),
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            **single_pod(wake_channel=channel),
        )

        async def noted_after(resync):
            """Runs the presence's timers until the table has its wait, after a resync of the channel where `resync`."""
            if resync:
                channel.resync()
            async with asyncio.timeout(NOTED_WITHIN_SECONDS):
                while store.empty_since_by_table.get(table_id.value) is None:
                    await time.advance(0)
                    await asyncio.sleep(0)

        with TestClient(app) as client:
            client.portal.call(noted_after, False)
            store.clear_empty_since(table_id)
            client.portal.call(noted_after, True)

        assert store.empty_since_by_table[table_id.value] is not None

    def test_a_dealt_table_with_a_time_left_over_is_kept_by_the_sweeps(self, sign_in_settings):
        time = FakeTime()
        store = FakeTableStore(clock=time.moment)
        tables = EndingSignal(store)
        tables.release_end.set()
        opened = tables.create(OPENER, CreateTable(command_id="command-open"))
        tables.sit(VISITOR, SitDown("command-sit-ben", opened.id, 2), streaming())
        tables.sit(THIRD, SitDown("command-sit-cleo", opened.id, 3), streaming())
        store.empty_since_by_table[opened.id] = time.moment() - timedelta(days=1)
        settings = sign_in_settings(empty_table_seconds=1).settings
        app = create_app(
            settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            stores=in_memory_stores(),
            **single_pod(),
        )

        with TestClient(app) as client:
            client.portal.call(time.advance, HOLD_SWEEP_EVERY_SECONDS)

        assert tables.end_checked.is_set() is False
        assert tables.view(OPENER, opened.id, streaming()).ended is None

    def test_the_lifespan_returns_only_after_an_end_whose_check_passed_has_committed(self, sign_in_settings):
        time = FakeTime()
        tables = EndingSignal(FakeTableStore(clock=time.moment))
        opened = tables.create(OPENER, CreateTable(command_id="command-open"))
        settings = sign_in_settings(empty_table_seconds=1).settings
        app = create_app(
            settings,
            issuer_calls=discovery_calls(),
            page_build=FIXTURE_DIRECTORY,
            tables=tables,
            rule_sets=in_memory_rule_sets(),
            stores=in_memory_stores(),
            clocks=Clocks(chair=time.clock),
            chair_scheduler=time,
            **single_pod(),
        )
        client = TestClient(app)
        client.__enter__()
        client.portal.start_task_soon(time.advance, HOLD_SWEEP_EVERY_SECONDS)
        assert tables.end_entered.wait(timeout=10)
        app.state.stop_streams()

        closing = threading.Thread(target=client.__exit__, args=(None, None, None))
        closing.start()
        closing.join(timeout=0.3)
        waited_for_the_end = closing.is_alive()
        tables.release_end.set()
        closing.join(timeout=10)

        ended = tables.view(OPENER, opened.id, streaming()).ended
        assert (waited_for_the_end, closing.is_alive(), ended is not None) == (True, False, True)

    def test_installs_the_web_auth_config_built_from_its_settings(self, sign_in_settings):
        sign_in = sign_in_settings()
        config = installed_web_auth_config(
            create_app(
                sign_in.settings,
                issuer_calls=discovery_calls(),
                page_build=FIXTURE_DIRECTORY,
                tables=in_memory_tables(),
                rule_sets=in_memory_rule_sets(),
                stores=in_memory_stores(),
                **single_pod(),
            )
        )
        assert isinstance(config, WebAuthConfig)
        assert config.session_secret.get_secret_value() == sign_in.session_secret

    def test_does_not_start_without_its_sign_in_files(self, sign_in_settings):
        settings = sign_in_settings().settings
        settings.session_secret_file.unlink()
        arguments = {
            "page_build": FIXTURE_DIRECTORY,
            "tables": in_memory_tables(),
            "rule_sets": in_memory_rule_sets(),
            "stores": in_memory_stores(),
            "issuer_calls": discovery_calls(),
            **single_pod(),
        }
        with pytest.raises(StartRefusedError, match="session_secret_file"):
            create_app(settings, **arguments)

    def test_account_route_reads_the_sessions_the_sign_in_wrote(self, sign_in_settings):
        sign_in = sign_in_settings()
        issuer = SkatIssuer(sign_in)
        app = create_app(
            sign_in.settings,
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            issuer_calls=issuer.calls,
            stores=in_memory_stores(),
            **single_pod(),
        )
        browser = TestClient(app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False)
        sign_in_through_issuer(browser, issuer)

        answer = browser.get(ACCOUNT_PATH)

        assert (answer.status_code, answer.json()) == (200, {"name": "alice"})

    def test_signs_members_in_to_the_stores_it_is_given(self, sign_in_settings):
        sign_in = sign_in_settings()
        issuer = SkatIssuer(sign_in)
        stores = in_memory_stores()
        app = create_app(
            sign_in.settings,
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            issuer_calls=issuer.calls,
            stores=stores,
            **single_pod(),
        )
        browser = TestClient(app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False)
        sign_in_through_issuer(browser, issuer)
        config = installed_web_auth_config(app)
        cookie = f"{config.session_cookie_name}={browser.cookies[config.session_cookie_name]}"
        request = Request({"type": "http", "headers": [(b"cookie", cookie.encode())]})
        session_id = session_id_from_request(request, config)
        assert session_id is not None
        session = stores.sessions.load(session_id)
        assert session is not None
        assert session.user.id == "subject"

    @pytest.mark.parametrize(
        ("path", "status"),
        [
            ("/", 200),
            (SIGN_IN_STYLESHEET, 200),
            ("/docs", 404),
            ("/redoc", 404),
            ("/openapi.json", 404),
        ],
    )
    def test_serves_the_page_and_its_assets_to_a_member_and_not_the_generated_documentation(
        self, sign_in_settings, path, status
    ):
        assert signed_in_client(sign_in_settings().settings).get(path).status_code == status

    @pytest.mark.parametrize("path", [f"{TABLE_PAGE_PREFIX}table-1%0A", f"{TABLES_PATH}/table-1%0A"])
    def test_a_path_with_a_control_character_answers_400_through_the_app(self, sign_in_settings, path):
        response = signed_in_client(sign_in_settings().settings).get(path)

        assert response.status_code == 400
        assert response.json() == {"detail": "Malformed request path"}

    def test_the_policy_admits_the_scripts_of_the_shell_and_of_every_languages_call_sign_in_page_by_their_hash(
        self, sign_in_settings
    ):
        response = signed_in_client(sign_in_settings().settings).get("/health")

        assert (
            f"script-src 'self' '{FIXTURE_SCRIPT_HASH}' '{CALL_PAGE_SCRIPT_HASHES['de']}' "
            f"'{CALL_PAGE_SCRIPT_HASHES['en']}';" in response.headers["content-security-policy"]
        )

    def test_the_policy_refuses_all_framing_while_no_call_origin_is_set(self, sign_in_settings):
        policy = directives(signed_in_client(sign_in_settings().settings).get("/health"))

        assert policy["frame-ancestors"] == "'none'"

    def test_the_policy_admits_the_call_origin_as_the_only_frame_ancestor_and_changes_nothing_else(
        self, sign_in_settings
    ):
        origin = "https://call.test.invalid:8443"
        unset = directives(signed_in_client(sign_in_settings().settings).get("/health"))
        configured = directives(signed_in_client(sign_in_settings(call_origin=origin).settings).get("/health"))

        assert configured.pop("frame-ancestors") == origin
        unset.pop("frame-ancestors")
        assert configured == unset


def test_the_process_is_ended_by_a_sigterm_to_itself_as_an_orchestrator_stops_it():
    received = []
    previous = signal.signal(signal.SIGTERM, lambda number, _frame: received.append(number))
    try:
        end_with_sigterm()
    finally:
        signal.signal(signal.SIGTERM, previous)

    assert received == [signal.SIGTERM]
