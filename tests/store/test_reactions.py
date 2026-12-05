"""Two pods sharing one real Redis share every table's shown reactions and every account's throw rate limit."""

import asyncio

import pytest
from redis.asyncio import Redis as AsyncRedis

from skat.store.reactions import RedisReactionLog
from skat.store.redis_clients import WAKE_KEY_PREFIX, shared_reactions
from skat.table.reacting import (
    REACTION_SHOWN_AT_MOST,
    REACTION_SHOWN_SECONDS,
    REACTION_WINDOW_SECONDS,
    REACTIONS_PER_WINDOW,
    Reaction,
    Thrown,
)

pytestmark = pytest.mark.redis

TABLE_A = "a" * 32
TABLE_B = "b" * 32


class TestTwoPodsSharingRedis:
    def test_a_reaction_thrown_on_one_pod_is_shown_by_the_other_in_throw_order(self, redis_url):
        async def scenario():
            pod_a, pod_b = shared_reactions(redis_url), shared_reactions(redis_url)

            first = await pod_a.throw(TABLE_A, "anna", Reaction.CHEERS, 2)
            second = await pod_b.throw(TABLE_A, "watcher", Reaction.GASP, None)
            third = await pod_a.throw(TABLE_A, "cleo", Reaction.FIRE, 1)

            return first, second, third, await pod_a.shown(TABLE_A), await pod_b.shown(TABLE_A)

        first, second, third, seen_a, seen_b = asyncio.run(scenario())
        expected = (
            Thrown(number=1, reaction=Reaction.CHEERS, by_seat=2),
            Thrown(number=2, reaction=Reaction.GASP, by_seat=None),
            Thrown(number=3, reaction=Reaction.FIRE, by_seat=1),
        )
        assert (first, second, third) == (1, 2, 3)
        assert seen_a == expected
        assert seen_b == expected

    def test_two_pods_enforce_the_same_per_account_rate_limit_across_tables(self, redis_url):
        async def scenario():
            pod_a, pod_b = shared_reactions(redis_url), shared_reactions(redis_url)
            pods = (pod_a, pod_b)
            tables = (TABLE_A, TABLE_B)

            allowed = [
                await pods[index % 2].throw(tables[index % 2], "anna", Reaction.CLAP, 1)
                for index in range(REACTIONS_PER_WINDOW)
            ]
            refused_on_b = await pod_b.throw(TABLE_A, "anna", Reaction.CLAP, 1)
            refused_on_a = await pod_a.throw(TABLE_B, "anna", Reaction.CLAP, 1)
            other_account = await pod_b.throw(TABLE_A, "ben", Reaction.LAUGH, 2)
            return allowed, refused_on_b, refused_on_a, other_account, await pod_a.shown(TABLE_A)

        allowed, refused_on_b, refused_on_a, other_account, shown_a = asyncio.run(scenario())
        assert all(number is not None for number in allowed)
        assert (refused_on_b, refused_on_a) == (None, None)
        assert other_account == REACTIONS_PER_WINDOW // 2 + 1
        assert [thrown.number for thrown in shown_a] == list(range(1, REACTIONS_PER_WINDOW // 2 + 2))

    def test_a_table_keeps_at_most_the_latest_shown_reactions_across_pods(self, redis_url):
        async def scenario():
            pod_a, pod_b = shared_reactions(redis_url), shared_reactions(redis_url)
            accounts = ("anna", "ben", "cleo")
            total = REACTION_SHOWN_AT_MOST + 4
            for index in range(total):
                pod = pod_a if index % 2 == 0 else pod_b
                number = await pod.throw(TABLE_A, accounts[index % len(accounts)], Reaction.KNOCK, (index % 3) + 1)
                assert number == index + 1
            return await pod_b.shown(TABLE_A)

        shown = asyncio.run(scenario())
        assert [thrown.number for thrown in shown] == list(range(5, REACTION_SHOWN_AT_MOST + 5))


class TestReactionWindowsOnControlledClock:
    def test_a_reaction_leaves_shown_at_the_shown_window_boundary_and_numbering_continues(self, redis_url):
        async def scenario():
            now = 1000.0
            client_a = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
            client_b = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
            try:
                pod_a = RedisReactionLog(client_a, key_prefix=WAKE_KEY_PREFIX, clock=lambda: now)
                pod_b = RedisReactionLog(client_b, key_prefix=WAKE_KEY_PREFIX, clock=lambda: now)

                first = await pod_a.throw(TABLE_A, "anna", Reaction.FIRE, 1)
                now = 1000.0 + REACTION_SHOWN_SECONDS - 0.001
                just_before = await pod_b.shown(TABLE_A)
                now = 1000.0 + REACTION_SHOWN_SECONDS
                at_boundary = await pod_b.shown(TABLE_A)
                second = await pod_b.throw(TABLE_A, "ben", Reaction.CLAP, 2)
                after_second = await pod_a.shown(TABLE_A)
                return first, just_before, at_boundary, second, after_second
            finally:
                await client_a.aclose()
                await client_b.aclose()

        first, just_before, at_boundary, second, after_second = asyncio.run(scenario())
        assert first == 1
        assert just_before == (Thrown(number=1, reaction=Reaction.FIRE, by_seat=1),)
        assert at_boundary == ()
        assert second == 2
        assert after_second == (Thrown(number=2, reaction=Reaction.CLAP, by_seat=2),)

    def test_rate_limit_budget_returns_at_the_window_boundary_across_instances(self, redis_url):
        async def scenario():
            now = 2000.0
            client_a = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
            client_b = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
            try:
                pod_a = RedisReactionLog(client_a, key_prefix=WAKE_KEY_PREFIX, clock=lambda: now)
                pod_b = RedisReactionLog(client_b, key_prefix=WAKE_KEY_PREFIX, clock=lambda: now)

                for _ in range(REACTIONS_PER_WINDOW):
                    assert await pod_a.throw(TABLE_A, "anna", Reaction.CHEERS, 1) is not None

                now = 2000.0 + REACTION_WINDOW_SECONDS - 0.001
                still_refused = await pod_b.throw(TABLE_A, "anna", Reaction.CHEERS, 1)

                now = 2000.0 + REACTION_WINDOW_SECONDS
                allowed_again = await pod_b.throw(TABLE_A, "anna", Reaction.CHEERS, 1)
                return still_refused, allowed_again
            finally:
                await client_a.aclose()
                await client_b.aclose()

        still_refused, allowed_again = asyncio.run(scenario())
        assert still_refused is None
        assert allowed_again == REACTIONS_PER_WINDOW + 1

    def test_same_millisecond_throws_keep_ascending_order_and_cap_to_the_latest(self, redis_url):
        async def scenario():
            client_a = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
            client_b = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
            try:
                pod_a = RedisReactionLog(client_a, key_prefix=WAKE_KEY_PREFIX, clock=lambda: 3000.0)
                pod_b = RedisReactionLog(client_b, key_prefix=WAKE_KEY_PREFIX, clock=lambda: 3000.0)
                accounts = ("anna", "ben", "cleo")
                for index in range(REACTION_SHOWN_AT_MOST + 2):
                    pod = pod_a if index % 2 == 0 else pod_b
                    await pod.throw(TABLE_A, accounts[index % len(accounts)], Reaction.FIRE, (index % 3) + 1)
                return await pod_b.shown(TABLE_A)
            finally:
                await client_a.aclose()
                await client_b.aclose()

        shown = asyncio.run(scenario())
        assert [thrown.number for thrown in shown] == list(range(3, REACTION_SHOWN_AT_MOST + 3))
