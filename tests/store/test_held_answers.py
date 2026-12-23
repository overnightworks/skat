"""Two pods sharing one real Redis hold each session's groups, which lapse on Redis's own expiry."""

import asyncio

import pytest
from agents.calling import callers_group
from pydantic import ValidationError
from redis import Redis

from skat.store.redis_clients import WAKE_KEY_PREFIX, shared_held_answers

pytestmark = pytest.mark.integration

SESSION = "session-of-anna"
LAPSES_AFTER_SECONDS = 30
GROUPS = frozenset({callers_group("account-of-ben"), callers_group("account-of-cleo")})


def held_key(redis):
    (key,) = redis.scan_iter(f"{WAKE_KEY_PREFIX}:calling:groups:*")
    return key


def test_the_groups_held_by_one_pod_are_read_by_the_other_and_replaced_by_either(redis_url):
    async def scenario():
        pod_a, pod_b = shared_held_answers(redis_url), shared_held_answers(redis_url)
        before = await pod_b.held(SESSION)
        await pod_a.hold(SESSION, groups=GROUPS, seconds=60)
        held = await pod_b.held(SESSION)
        await pod_b.hold(SESSION, groups=frozenset(), seconds=60)
        return before, held, await pod_a.held(SESSION)

    assert asyncio.run(scenario()) == (None, GROUPS, frozenset())


def test_the_groups_lapse_by_redis_expiry_within_their_seconds(redis_url):
    asyncio.run(shared_held_answers(redis_url).hold(SESSION, groups=GROUPS, seconds=LAPSES_AFTER_SECONDS))

    with Redis.from_url(redis_url) as redis:
        lapse_in_ms = redis.pttl(held_key(redis))

    assert 0 < lapse_in_ms <= LAPSES_AFTER_SECONDS * 1000


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(b"1", id="a-bare-number"),
        pytest.param(b'{"groups": []}', id="an-object"),
        pytest.param(b"[1]", id="a-list-of-other-than-paths"),
        pytest.param(b"not json", id="no-json"),
    ],
)
def test_a_held_value_that_is_no_list_of_paths_fails_loud(redis_url, value):
    asyncio.run(shared_held_answers(redis_url).hold(SESSION, groups=GROUPS, seconds=60))
    with Redis.from_url(redis_url) as redis:
        redis.set(held_key(redis), value, keepttl=True)

    reading = shared_held_answers(redis_url).held(SESSION)
    with pytest.raises(ValidationError):
        asyncio.run(reading)
