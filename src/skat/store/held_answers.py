"""The answers to whether a session's person may call agents, held in the Redis every pod shares until they lapse."""

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from redis.asyncio import Redis as AsyncRedis

__all__ = ["RedisHeldAnswers"]

_MEMBER: Final = b"1"
_NOT_MEMBER: Final = b"0"


class RedisHeldAnswers:
    """One key per session, holding "member" or "not a member" and lapsing by Redis's own expiry, so no pod sweeps and
    every pod reads what another pod held. A failing Redis raises: the caller's request fails, nothing is guessed.
    """

    def __init__(self, client: AsyncRedis, *, key_prefix: str) -> None:
        self._client = client
        self._key_prefix = key_prefix

    def _key(self, session_id: str) -> str:
        return f"{self._key_prefix}:calling:held:{session_id}"

    async def held(self, session_id: str) -> bool | None:
        """The answer held for the session, None when none is held."""
        raw = await self._client.get(self._key(session_id))
        return None if raw is None else raw == _MEMBER

    async def hold(self, session_id: str, *, is_member: bool, seconds: float) -> None:
        """Hold the answer for the session for `seconds`, replacing the one held."""
        await self._client.set(self._key(session_id), _MEMBER if is_member else _NOT_MEMBER, px=round(seconds * 1000))
