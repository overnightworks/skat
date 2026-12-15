"""The reactions thrown at each table and each account's recent throws, held in the Redis every pod shares.

Every pod writes and reads the same short-lived reaction window (`REACTION_SHOWN_SECONDS`, at most
`REACTION_SHOWN_AT_MOST` per table) and per-account rate-limit window (`REACTIONS_PER_WINDOW` within
`REACTION_WINDOW_SECONDS`), each through one atomic Lua script on Redis's own clock by default so pods neither drop
reactions across streams nor bypass the per-account rate limit.
"""

from typing import TYPE_CHECKING, Final, cast

from skat.table.reacting import (
    REACTION_SHOWN_AT_MOST,
    REACTION_SHOWN_SECONDS,
    REACTION_WINDOW_SECONDS,
    REACTIONS_PER_WINDOW,
    Thrown,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from redis.asyncio import Redis as AsyncRedis
    from redis.commands.core import AsyncScript

__all__ = ["RedisReactionLog"]

# Keeps each table's reaction numbers strictly increasing through a session while letting ended tables expire.
_SEQUENCE_TTL_MS: Final = 24 * 60 * 60 * 1000
_SHOWN_MS: Final = round(REACTION_SHOWN_SECONDS * 1000)
_WINDOW_MS: Final = round(REACTION_WINDOW_SECONDS * 1000)

_LUA_THROW: Final = """
local account_key = KEYS[1]
local table_key = KEYS[2]
local seq_key = KEYS[3]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_per_window = tonumber(ARGV[3])
local shown_ms = tonumber(ARGV[4])
local shown_at_most = tonumber(ARGV[5])
local seq_ttl_ms = tonumber(ARGV[6])
local table_id = ARGV[7]
local seat_text = ARGV[8]
local reaction = ARGV[9]

if not now_ms then
    local clock = redis.call('TIME')
    now_ms = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
end

redis.call('ZREMRANGEBYSCORE', account_key, '-inf', now_ms - window_ms)
if redis.call('ZCARD', account_key) >= max_per_window then
    return nil
end

local number = redis.call('INCR', seq_key)
redis.call('PEXPIRE', seq_key, seq_ttl_ms)

redis.call('ZADD', account_key, now_ms, table_id .. ':' .. number)
redis.call('PEXPIRE', account_key, window_ms)

redis.call('ZREMRANGEBYSCORE', table_key, '-inf', now_ms - shown_ms)
local member = string.format('%012d:%s:%s', number, seat_text, reaction)
redis.call('ZADD', table_key, now_ms, member)
redis.call('ZREMRANGEBYRANK', table_key, 0, -shown_at_most - 1)
redis.call('PEXPIRE', table_key, shown_ms)

return number
"""

_LUA_SHOWN: Final = """
local table_key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local shown_ms = tonumber(ARGV[2])

if not now_ms then
    local clock = redis.call('TIME')
    now_ms = tonumber(clock[1]) * 1000 + math.floor(tonumber(clock[2]) / 1000)
end

return redis.call('ZRANGEBYSCORE', table_key, string.format('(%.0f', now_ms - shown_ms), '+inf')
"""


def _decode_thrown(raw: bytes) -> Thrown:
    number_text, seat_text, reaction = raw.decode().split(":", 2)
    by_seat = None if not seat_text else int(seat_text)
    return Thrown(number=int(number_text), reaction=reaction, by_seat=by_seat)


class RedisReactionLog:
    """Shared reaction log backed by Redis sorted sets and atomic Lua scripts.

    When `clock` is omitted, Redis's own `TIME` decides both windows so pods with drifting clocks agree on every
    expiry and rate limit. Passing `clock` lets tests advance time deterministically without waiting.
    """

    def __init__(self, client: AsyncRedis, *, key_prefix: str, clock: Callable[[], float] | None = None) -> None:
        self._key_prefix = key_prefix
        self._clock = clock
        self._throw_script: AsyncScript = client.register_script(_LUA_THROW)
        self._shown_script: AsyncScript = client.register_script(_LUA_SHOWN)

    def _account_key(self, account_id: str) -> str:
        return f"{self._key_prefix}:reactions:account:{account_id}"

    def _table_key(self, table_id: str) -> str:
        return f"{self._key_prefix}:reactions:table:{table_id}"

    def _sequence_key(self, table_id: str) -> str:
        return f"{self._key_prefix}:reactions:seq:{table_id}"

    def _now_ms(self) -> str:
        return "" if self._clock is None else str(round(self._clock() * 1000))

    async def throw(self, table_id: str, account_id: str, reaction: str, by_seat: int | None) -> int | None:
        """Atomically check the account's rate limit and record the throw; return its table number or None."""
        seat_text = "" if by_seat is None else str(by_seat)
        return cast(
            "int | None",
            await self._throw_script(
                keys=[self._account_key(account_id), self._table_key(table_id), self._sequence_key(table_id)],
                args=[
                    self._now_ms(),
                    _WINDOW_MS,
                    REACTIONS_PER_WINDOW,
                    _SHOWN_MS,
                    REACTION_SHOWN_AT_MOST,
                    _SEQUENCE_TTL_MS,
                    table_id,
                    seat_text,
                    reaction,
                ],
            ),
        )

    async def shown(self, table_id: str) -> tuple[Thrown, ...]:
        """The table's reactions that are still shown, the oldest first."""
        raw_items = cast(
            "list[bytes]",
            await self._shown_script(
                keys=[self._table_key(table_id)],
                args=[self._now_ms(), _SHOWN_MS],
            ),
        )
        return tuple(_decode_thrown(raw) for raw in raw_items)
