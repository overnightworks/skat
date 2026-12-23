"""The presences of two pods on one real Redis: one account's streams count once, and a stream that ended on one pod
wakes the table's streams on the other.
"""

import asyncio

import pytest

from skat.store.redis_clients import shared_stream_leases
from skat.web.presence_timers import STREAM_LEASE_LASTS
from skat.web.wakes import TableTopic
from tests.support.idle_presence import idle_presence, idle_wakes

pytestmark = pytest.mark.integration

TABLE = "t" * 32
WOKEN_WITHIN_SECONDS = 15


def pods_on(redis_url, wakes=None):
    return (
        idle_presence(leases=shared_stream_leases(redis_url, lasts=STREAM_LEASE_LASTS)),
        idle_presence(wakes=wakes, leases=shared_stream_leases(redis_url, lasts=STREAM_LEASE_LASTS)),
    )


class TestOneAccountAsTwoHolders:
    def test_counts_as_one_watcher_on_both_pods_until_its_last_stream_closes(self, redis_url):
        first, second = pods_on(redis_url)

        async def scenario():
            here = await first.subscribe(TABLE, "anna", lambda: None)
            there = await second.subscribe(TABLE, "anna", lambda: None)
            both = (await first.attendance(TABLE)).streams, (await second.attendance(TABLE)).streams
            await first.close(here)
            remaining = (await second.attendance(TABLE)).streams
            await second.close(there)
            return both, remaining, (await first.attendance(TABLE)).streams

        both, remaining, after = asyncio.run(scenario())

        assert (both, remaining, after) == (({"anna"}, {"anna"}), {"anna"}, frozenset())

    def test_lists_the_watchers_of_each_table_across_two_pods(self, redis_url):
        first, second = pods_on(redis_url)

        async def scenario():
            await first.subscribe(TABLE, "anna", lambda: None)
            await second.subscribe("o" * 32, "ben", lambda: None)
            present = await first.roster()
            return {table_id: present.at(table_id).streams for table_id in (TABLE, "o" * 32)}

        assert asyncio.run(scenario()) == {TABLE: {"anna"}, "o" * 32: {"ben"}}


class TestACloseWithRedisAway:
    def test_wakes_the_streams_of_the_table(self, redis_url, relay_in_front_of):
        redis = relay_in_front_of(redis_url)
        wakes = idle_wakes()
        pod = idle_presence(wakes=wakes, leases=shared_stream_leases(redis.url, lasts=STREAM_LEASE_LASTS))
        woken = []

        async def scenario():
            subscription = await pod.subscribe(TABLE, "anna", lambda: None)
            wakes.register([TableTopic(TABLE)], lambda: woken.append(True))
            redis.sever()
            await pod.close(subscription)

        asyncio.run(scenario())

        assert woken == [True]


class TestALapse:
    def test_of_a_stream_ended_on_one_pod_wakes_the_streams_of_the_table_on_another(self, redis_url):
        wakes = idle_wakes()
        first, second = pods_on(redis_url, wakes)

        async def scenario():
            arrived = asyncio.Event()
            wakes.register([TableTopic(TABLE)], arrived.set)
            await first.close(await first.subscribe(TABLE, "anna", lambda: None))
            serving = asyncio.create_task(second.serve_lapses())
            try:
                async with asyncio.timeout(WOKEN_WITHIN_SECONDS):
                    await arrived.wait()
            finally:
                serving.cancel()

        asyncio.run(scenario())
