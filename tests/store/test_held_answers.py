"""Two pods sharing one real Redis hold one answer per session, which lapses on Redis's own expiry."""

import asyncio

import pytest
from redis import Redis

from skat.store.redis_clients import WAKE_KEY_PREFIX, shared_held_answers

pytestmark = pytest.mark.redis

SESSION = "session-of-anna"
LAPSES_AFTER_SECONDS = 30


def test_an_answer_held_by_one_pod_is_read_by_the_other_and_replaced_by_either(redis_url):
    async def scenario():
        pod_a, pod_b = shared_held_answers(redis_url), shared_held_answers(redis_url)
        before = await pod_b.held(SESSION)
        await pod_a.hold(SESSION, is_member=True, seconds=60)
        held_as_member = await pod_b.held(SESSION)
        await pod_b.hold(SESSION, is_member=False, seconds=60)
        return before, held_as_member, await pod_a.held(SESSION)

    assert asyncio.run(scenario()) == (None, True, False)


def test_an_answer_lapses_by_redis_expiry_within_its_seconds(redis_url):
    asyncio.run(shared_held_answers(redis_url).hold(SESSION, is_member=True, seconds=LAPSES_AFTER_SECONDS))

    with Redis.from_url(redis_url) as redis:
        (key,) = redis.scan_iter(f"{WAKE_KEY_PREFIX}:calling:held:*")
        lapse_in_ms = redis.pttl(key)

    assert 0 < lapse_in_ms <= LAPSES_AFTER_SECONDS * 1000
