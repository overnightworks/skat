"""The pulse that asks an agent again is a claim stored with the table, so two real `skat serve` processes on one
database send exactly one pulse per due ask, up to the cap, to an agent that never read the version, and the process
that is left sends the pulse of an ask that falls due after the other was killed.
"""

import asyncio
import threading
import time
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from agents.mcp_server import ResourceChange
from agents.mcp_server.redis_place_store import RedisPlaceStore
from agents.member import PlaceRef, place_view_uri
from agents.tools import Principal
from redis.asyncio import Redis as AsyncRedis

from skat.store.redis_clients import WAKE_KEY_PREFIX
from skat.table.asking import ASK_AGAIN_AFTER, ASKS_AGAIN
from skat.table.member_place import TABLE_PLACE_KIND
from skat.web.presence import PAUSE_SWEEP_EVERY_SECONDS
from tests.support.pods import Pods, running_pods
from tests.support.sign_in_settings import TEST_ISSUER

if TYPE_CHECKING:
    from collections.abc import Iterator

    from agents.mcp_server.place_store import ListeningTurn, PlaceSignal

pytestmark = [pytest.mark.postgres, pytest.mark.redis]

ONE_ASK = timedelta(seconds=ASK_AGAIN_AFTER)
POLL_SECONDS = 0.2
# What a loaded runner may add to the sweep that sends a pulse.
MARGIN_SECONDS = 30
PULSED_WITHIN_SECONDS = PAUSE_SWEEP_EVERY_SECONDS + MARGIN_SECONDS
# Long enough for every pod to sweep a few times, which a second pulse of the same ask would need.
SETTLED_FOR_SECONDS = 3 * PAUSE_SWEEP_EVERY_SECONDS + 2
FOLLOWING_WITHIN_SECONDS = 30


@pytest.fixture
def pods(postgres_template, tmp_path) -> Iterator[Pods]:
    with running_pods(postgres_template, tmp_path) as running:
        yield running


class AgentPulses:
    """The signals told to one agent on its view of one table, read from the wake channel the pods publish to."""

    def __init__(self, redis_url: str, account_id: str, table_id: str) -> None:
        self._redis_url = redis_url
        self._principal = Principal(iss=TEST_ISSUER, sub=account_id)
        self._uri = place_view_uri(PlaceRef(kind=TABLE_PLACE_KIND, id=table_id))
        self._told = 0
        self._failures: list[Exception] = []
        self._following = threading.Event()
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=lambda: asyncio.run(self._follow()))

    @property
    def told(self) -> int:
        return self._told

    def _on_signal(self, signal: PlaceSignal | ListeningTurn) -> None:
        if isinstance(signal, ResourceChange) and signal.principal == self._principal and signal.uri == self._uri:
            self._told += 1

    async def _follow(self) -> None:
        client = AsyncRedis.from_url(self._redis_url)  # pyright: ignore[reportUnknownMemberType]
        try:
            store = RedisPlaceStore(client, key_prefix=WAKE_KEY_PREFIX)
            async with store.following(
                on_resync=lambda: None,
                on_signal=self._on_signal,
                on_failed=self._failures.append,
                ready_within=timedelta(seconds=FOLLOWING_WITHIN_SECONDS),
            ):
                self._following.set()
                while not self._stopping.is_set():  # noqa: ASYNC110 - a thread's flag, not an event of this loop
                    await asyncio.sleep(POLL_SECONDS)
        finally:
            await client.aclose()

    @contextmanager
    def listening(self) -> Iterator[AgentPulses]:
        self._thread.start()
        try:
            assert self._following.wait(FOLLOWING_WITHIN_SECONDS), "the wake channel was not followed in time"
            yield self
        finally:
            self._stopping.set()
            self._thread.join()
        assert self._failures == []


def wait_until_told(pulses: AgentPulses, count: int) -> None:
    since = time.monotonic()
    while pulses.told < count:
        assert time.monotonic() - since < PULSED_WITHIN_SECONDS, f"{count} pulses were not told in time"
        time.sleep(POLL_SECONDS)


def wait_settled(pulses: AgentPulses, count: int) -> None:
    """Every pulse of the asks due so far was told once, and no more comes from either process."""
    wait_until_told(pulses, count)
    time.sleep(SETTLED_FOR_SECONDS)
    assert pulses.told == count


class AgentAtATable:
    """A dealt table on the first process where a seeded agent holds the seat the table waits for."""

    def __init__(self, pods: Pods) -> None:
        self.pods = pods
        self.table_id, cookies = pods.three_seated()
        view = pods.table_at(pods.first, self.table_id, cookies[0])
        self.account_id = pods.seat_agent(self.table_id, view["hand"]["auction"]["turn_seat"])

    def pulses(self) -> AgentPulses:
        return AgentPulses(self.pods.redis_url, self.account_id, self.table_id)

    def one_more_ask_falls_due(self) -> None:
        self.pods.back_date_the_wait(self.table_id, ONE_ASK)


class TestBothProcessesRun:
    def test_one_pulse_is_sent_per_due_ask_up_to_the_cap_to_an_agent_that_never_read_the_version(self, pods):
        table = AgentAtATable(pods)

        with table.pulses().listening() as pulses:
            told = []
            for ask in range(ASKS_AGAIN + 1):
                table.one_more_ask_falls_due()
                if ask < ASKS_AGAIN:
                    wait_until_told(pulses, ask + 1)
                time.sleep(SETTLED_FOR_SECONDS)
                told.append(pulses.told)

        assert told == [1, 2, 2]
        assert pods.ask_claim(table.table_id) is None


class TestAPodIsKilled:
    def test_the_other_process_sends_the_pulse_of_an_ask_that_falls_due_after_the_kill_once(self, pods):
        table = AgentAtATable(pods)

        with table.pulses().listening() as pulses:
            pods.first.kill()
            table.one_more_ask_falls_due()

            wait_settled(pulses, 1)
