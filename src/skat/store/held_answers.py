"""The groups that may let a session's person call agents, held in the Redis every pod shares until they lapse."""

from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

if TYPE_CHECKING:
    from redis.asyncio import Redis as AsyncRedis

__all__ = ["RedisHeldAnswers"]

_GROUP_PATHS: Final = TypeAdapter(tuple[str, ...])


class RedisHeldAnswers:
    """One key per session, holding a JSON list of group paths and lapsing by Redis's own expiry, so no pod sweeps and
    every pod reads what another pod held. An empty list is an answer, a missing key is none. A failing Redis and a
    value that is no list of paths raise: the caller's request fails, nothing is guessed.
    """

    def __init__(self, client: AsyncRedis, *, key_prefix: str) -> None:
        self._client = client
        self._key_prefix = key_prefix

    def _key(self, session_id: str) -> str:
        return f"{self._key_prefix}:calling:groups:{session_id}"

    async def held(self, session_id: str) -> frozenset[str] | None:
        """The groups held for the session, None when none are held."""
        raw = await self._client.get(self._key(session_id))
        return None if raw is None else frozenset(_GROUP_PATHS.validate_json(raw))

    async def hold(self, session_id: str, *, groups: frozenset[str], seconds: float) -> None:
        """Hold the groups for the session for `seconds`, replacing the ones held."""
        paths = _GROUP_PATHS.dump_json(tuple(sorted(groups)))
        await self._client.set(self._key(session_id), paths, px=round(seconds * 1000))
