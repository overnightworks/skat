import copy
import itertools
import json
import threading
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from agents.mcp_wire import PROTOCOL_VERSION, PROTOCOL_VERSION_HEADER
from fastapi.testclient import TestClient
from mcp.shared.inbound import MCP_METHOD_HEADER, MCP_NAME_HEADER, NAME_BEARING_METHODS
from mcp_types import CLIENT_CAPABILITIES_META_KEY, PROTOCOL_VERSION_META_KEY
from webauth.config import installed_web_auth_config

from skat.engine.deal import positions_from
from skat.host.app import END_ANSWER_RECOVERY_SECONDS, UNPLAYED_SWEEP_SECONDS, Clocks, create_app
from skat.table.rule_sets import RuleSetService
from skat.table.service import TableService
from skat.web.presence_timers import HOLD_SWEEP_EVERY_SECONDS, PAUSE_SWEEP_EVERY_SECONDS
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLE_SIT_SUFFIX, TABLE_STAND_SUFFIX, TABLES_PATH
from tests.support.fake_rule_sets import FakeRuleSetStore, in_memory_rule_sets
from tests.support.fake_tables import FakeTableStore, in_memory_tables
from tests.support.in_memory_stores import in_memory_stores, single_pod
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.payload_cards import DEALER_SEAT, seated_three, with_known_deal
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.signed_in import signed_in_member
from tests.support.skat_issuer import discovery_calls
from tests.web.support.playing import Table

FETCH = {"accept": "application/json"}
NAVIGATION = {"accept": "text/html"}
UNKNOWN_ID = "0" * 32
SERVER_START_SECONDS = 1000.0
FAKE_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
SWEEP_SECONDS = (
    UNPLAYED_SWEEP_SECONDS,
    HOLD_SWEEP_EVERY_SECONDS,
    PAUSE_SWEEP_EVERY_SECONDS,
    END_ANSWER_RECOVERY_SECONDS,
)


def stored(skat):
    return copy.deepcopy((skat.store.tables, skat.store.receipts, skat.store.book))


def stored_but_for_the_claims(skat):
    """The stored rows with each table's claim of the next pulse left out, which the ask moves."""
    tables, receipts, book = stored(skat)
    return {table_id: replace(table, ask_due_at=None) for table_id, table in tables.items()}, receipts, book


class FakeTime:
    """A monotonic clock and a scheduler on it: `advance` runs every action that falls due, in due order, and
    `callers` keeps the thread of each call of `schedule`. `pending` counts the presence's timers: the server's hourly
    end of unplayed tables and its sweep of the chair holds always wait and are no timer of a table."""

    def __init__(self, now=SERVER_START_SECONDS):
        self.now = now
        self._scheduled = []
        self.callers = []

    # a clock reading of this fake
    def clock(self):
        return self.now

    def moment(self):
        """The wall-clock time this clock stands for, which a service stamps its tables with."""
        return FAKE_EPOCH + timedelta(seconds=self.now)

    def schedule(self, delay, action):
        self.callers.append(threading.get_ident())
        self._scheduled.append((self.now + delay, action, delay in SWEEP_SECONDS))

    def store_timer(self, delay, action):
        """A timer of a store the presence works through, not one of the presence: `pending` does not count it."""
        self._scheduled.append((self.now + delay, action, True))

    def cancel_all(self):
        self._scheduled.clear()

    @property
    def pending(self):
        return sum(1 for _, _, sweeps in self._scheduled if not sweeps)

    async def advance(self, seconds):
        horizon = self.now + seconds
        while due := [entry for entry in self._scheduled if entry[0] <= horizon]:
            entry = min(due, key=lambda scheduled: scheduled[0])
            self._scheduled.remove(entry)
            self.now = max(self.now, entry[0])
            await entry[1]()
        self.now = horizon


class WiredTableService(TableService):
    """The service the test hands the app, remembering the clone the app wires: the one its routes and timers use."""

    def __init__(self, *arguments, wired, view_signal_through=None, **options):
        super().__init__(*arguments, **options)
        self._wired = wired
        self._view_signal_through = view_signal_through

    def with_standing_signal(self, signal):
        clone = super().with_standing_signal(signal)
        self._wired.append(clone)
        return clone

    def with_tools_signal(self, signal):
        clone = super().with_tools_signal(signal)
        self._wired.append(clone)
        return clone

    def with_sharing(self, sharing):
        clone = super().with_sharing(sharing)
        self._wired.append(clone)
        return clone

    def with_view_signal(self, signal):
        clone = super().with_view_signal(
            signal if self._view_signal_through is None else self._view_signal_through(signal)
        )
        self._wired.append(clone)
        return clone


class Skat:
    def __init__(
        self,
        sign_in_settings,
        store=None,
        stores=None,
        now=None,
        view_signal_through=None,
        pod=None,
        chair_clock=None,
        wall_clock=None,
        **app_options,
    ):
        self.stores = stores if stores is not None else in_memory_stores()
        self.store = store if store is not None else FakeTableStore()
        if isinstance(self.store, FakeTableStore) and chair_clock is not None:
            # The store's clock, on which a chair hold falls due, runs with the presence's.
            self.store.clock = lambda: FAKE_EPOCH + timedelta(seconds=chair_clock())
        self.rule_set_store = FakeRuleSetStore()
        self._wired = []
        clocks = Clocks(
            **({} if chair_clock is None else {"chair": chair_clock}),
            **({} if wall_clock is None else {"wall": wall_clock}),
        )
        settings = sign_in_settings().settings
        self.app = create_app(
            settings,
            page_build=FIXTURE_DIRECTORY,
            tables=WiredTableService(
                self.store,
                wired=self._wired,
                view_signal_through=view_signal_through,
                **({} if now is None else {"now": now}),
            ),
            rule_sets=RuleSetService(self.rule_set_store),
            stores=self.stores,
            clocks=clocks,
            **{"issuer_calls": discovery_calls(settings.oidc_issuer), **app_options},
            **single_pod(chair_clock=chair_clock, chair_scheduler=app_options.get("chair_scheduler"), **(pod or {})),
        )
        self.config = installed_web_auth_config(self.app)
        self.client = TestClient(self.app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False)

    @property
    def tables(self):
        """The table service as the app wired it, which tells a listening agent when its standing changed."""
        return self._wired[-1]

    def member(self, account=None, **seed_options):
        """A member with a session of their own; with `account`, a further device of that account."""
        member = signed_in_member(self.stores, self.config, account=account, **seed_options)
        return {"cookie": member.session.cookie_header, **FETCH}, member.account

    def create(self, headers, command_id="command-0001", series_length=36, **extra):
        return self.client.post(
            TABLES_PATH,
            json={"command_id": command_id, "series_length": series_length, **extra},
            headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
        )

    def opened_table(self, headers):
        """The id of a table a person opened and sits at, chair 1, with no session left on the client."""
        table_id = self.create(headers).json()["id"]
        self.client.cookies.clear()
        return table_id

    def sit(self, headers, table_id, seat, command_id="command-sit", **extra):
        return self.client.post(
            f"{TABLES_PATH}/{table_id}{TABLE_SIT_SUFFIX}",
            json={"command_id": command_id, "seat": seat, **extra},
            headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
        )

    def sat_down(self, headers, table_id, seat, command_id="command-sit"):
        """A person's sit, with no session left on the client."""
        answer = self.sit(headers, table_id, seat, command_id=command_id)
        self.client.cookies.clear()
        return answer

    def stand(self, headers, table_id, command_id="command-stand", **extra):
        return self.client.post(
            f"{TABLES_PATH}/{table_id}{TABLE_STAND_SUFFIX}",
            json={"command_id": command_id, **extra},
            headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
        )


def unnamed_lines(lines):
    """The lines of an event stream without its named events, so the table views and the heartbeats remain."""
    named = False
    for line in lines:
        if line.startswith("event: "):
            named = True
        elif not named:
            yield line
        elif line == "":
            named = False


def read_the_first_round(lines):
    """Reads the first view and the event attention that follows it; the server then idles at its wake, so a
    stream closed afterwards is gone at once."""
    next(line for line in lines if line.startswith("data: "))
    assert next(lines, "") == ""
    assert next(lines) == "event: attention"
    next(lines)


def events_of(lines):
    """The events of an event stream as (name, data) pairs, the unnamed ones under `message`; heartbeats are skipped."""
    name, data = "message", None
    for line in lines:
        if line == "":
            if data is not None:
                yield name, data
            name, data = "message", None
        elif line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            data = line.removeprefix("data: ")


@contextmanager
def event_streams_of(server, table_id, people, *, opened=lambda events: None):
    """One open stream per person; yields each stream's events as (name, data) pairs. `opened` reads from a stream's
    events once it is open, before the next person's opens."""
    with ExitStack() as open_streams:
        decoded = []
        for headers, _ in people:
            stream = open_streams.enter_context(
                server.client.stream("GET", f"{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}", headers=headers)
            )
            events = events_of(stream.iter_lines())
            opened(events)
            server.client.cookies.clear()
            decoded.append(events)
        yield decoded


def read_the_first_events(events):
    """The view and the attention count a stream opens with, as (name, data) pairs."""
    first = list(itertools.islice(events, 2))
    assert [name for name, _ in first] == ["message", "attention"]
    return first


@contextmanager
def streams_of(server, table_id, people):
    """One open stream per person; yields each stream's decoded messages, its first view already read."""
    with event_streams_of(server, table_id, people, opened=read_the_first_events) as streams:
        yield [(json.loads(data) for name, data in events if name == "message") for events in streams]


def mcp_message(method, params=None):
    """The headers and the JSON-RPC body of one request at the served revision, as an agent's client sends them."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": {
            **(params or {}),
            "_meta": {PROTOCOL_VERSION_META_KEY: PROTOCOL_VERSION, CLIENT_CAPABILITIES_META_KEY: {}},
        },
    }
    headers = {PROTOCOL_VERSION_HEADER: PROTOCOL_VERSION, MCP_METHOD_HEADER: method}
    if method in NAME_BEARING_METHODS:
        headers[MCP_NAME_HEADER] = body["params"][NAME_BEARING_METHODS[method]]
    return headers, body


class AgentTable(Table):
    """The known hand dealt at a table where the agent's account holds the chair of `position`.

    The agent takes its chair through the tools: it opens the table at chair 1 and sits down at the others. The
    other two chairs are people's, and the watcher is a fourth member. `at[position]` of the agent is a cookie
    session for its account, for the direct reads that compare the routes with the tools. `options` are the table's
    options as its opener names them.
    """

    def __init__(self, skat, agent, position, options=None):
        self.skat = skat
        self._commands = itertools.count(1)
        agent_seat = next(seat for seat, held in positions_from(DEALER_SEAT).items() if held is position)
        agent_headers = agent.admitted()
        people = [skat.member() for _ in range(3)]
        others = iter(headers for headers, _ in people)
        by_seat = {seat: agent_headers if seat == agent_seat else next(others) for seat in (1, 2, 3)}
        opened_with = {} if options is None else {"options": options}
        if agent_seat == 1:
            self.table_id = agent.open_table(**opened_with).json()["id"]
        else:
            self.table_id = skat.create(by_seat[1], **opened_with).json()["id"]
        for seat in (2, 3):
            if seat == agent_seat:
                agent.sit_down(self.table_id, seat)
            else:
                skat.sit(by_seat[seat], self.table_id, seat, command_id=f"command-sit-{seat}")
        with_known_deal(skat, self.table_id)
        self.at = {held: by_seat[seat] for seat, held in positions_from(DEALER_SEAT).items()}
        self.watcher = people[2][0]


def advance(skat, time, seconds):
    skat.client.portal.call(time.advance, seconds)


def message_body(raw):
    return json.loads(raw.removeprefix("data: "))


def message_at_version(lines, version):
    """The stream's message at a version; someone joining wakes the stream with the old one first."""
    for line in unnamed_lines(lines):
        if line.startswith("data: ") and message_body(line)["version"] == version:
            return line
    return pytest.fail(f"the stream ended before version {version}")


def account_of(skat, agent):
    return skat.stores.accounts.get(agent.subject).id


def read(skat, headers, table_id):
    return skat.client.get(f"{TABLES_PATH}/{table_id}", headers=headers)


def skat_app(sign_in_settings, stores):
    settings = sign_in_settings().settings
    return create_app(
        settings,
        page_build=FIXTURE_DIRECTORY,
        tables=in_memory_tables(),
        rule_sets=in_memory_rule_sets(),
        stores=stores,
        issuer_calls=discovery_calls(settings.oidc_issuer),
        **single_pod(),
    )


def restarted(skat, hold, **options):
    """The same stores under a freshly built app, as after a restart."""
    return Skat(lambda: hold, store=skat.store, stores=skat.stores, **options)


def three_seated_and_a_watcher(server):
    """Anna, Ben and Cleo in seats 1 to 3, the fourth member Dora watching; returns the id and all four."""
    table_id, people = seated_three(server)
    server.client.cookies.clear()
    return table_id, people


class WaitsOnTheClock:
    """The base of a scene with a `skat` and a fake `time`: it waits by advancing the clock."""

    def wait(self, seconds):
        advance(self.skat, self.time, seconds)


def running_skat(hold, issuer, time, **wiring):
    """A Skat with its client open, for a fixture to `yield from`; `wiring` is passed on to `Skat`."""
    skat = Skat(
        lambda: hold,
        issuer_calls=issuer.calls,
        chair_clock=time.clock,
        chair_scheduler=time,
        now=time.moment,
        **wiring,
    )
    with skat.client:
        yield skat


def issuer_skat(hold, issuer):
    """A Skat whose issuer calls are the fake issuer's, with its client open, for a fixture named `skat`."""
    skat = Skat(lambda: hold, issuer_calls=issuer.calls)
    with skat.client:
        yield skat


def changing_skat(hold, issuer, time, changes):
    """`running_skat` whose resource changes are the recorded ones, for a fixture named `skat`."""
    yield from running_skat(hold, issuer, time, resource_changes=changes.wired)


class IssuerSkat:
    """The base of a test class whose `skat` is `issuer_skat`: a fixture named `skat` cannot be assigned in a class."""

    @pytest.fixture
    def skat(self, hold, issuer):
        yield from issuer_skat(hold, issuer)


class HeldSkat:
    """The base of a test class whose `skat` is one plain app on the hold's settings."""

    @pytest.fixture
    def skat(self, hold):
        return Skat(lambda: hold)
