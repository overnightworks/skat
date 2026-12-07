"""Two pods sharing one real Redis hold one answer per session, which lapses on Redis's own expiry."""

import asyncio
import time

import pytest

from skat.store.redis_clients import shared_held_answers

pytestmark = pytest.mark.redis

SESSION = "session-of-anna"
LAPSES_AFTER_SECONDS = 0.2


def test_an_answer_held_by_one_pod_is_read_by_the_other_and_replaced_by_either(redis_url):
    async def scenario():
        pod_a, pod_b = shared_held_answers(redis_url), shared_held_answers(redis_url)
        before = await pod_b.held(SESSION)
        await pod_a.hold(SESSION, is_member=True, seconds=60)
        held_as_member = await pod_b.held(SESSION)
        await pod_b.hold(SESSION, is_member=False, seconds=60)
        return before, held_as_member, await pod_a.held(SESSION)

    assert asyncio.run(scenario()) == (None, True, False)


def test_an_answer_lapses_by_itself_once_its_seconds_have_passed(redis_url):
    async def scenario():
        pods = shared_held_answers(redis_url)
        await pods.hold(SESSION, is_member=True, seconds=LAPSES_AFTER_SECONDS)
        deadline = time.monotonic() + 10
        while await pods.held(SESSION) is not None and time.monotonic() < deadline:  # noqa: ASYNC110
            await asyncio.sleep(LAPSES_AFTER_SECONDS)
        return await pods.held(SESSION)

    assert asyncio.run(scenario()) is None
