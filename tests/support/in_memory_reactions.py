"""In-memory `ReactionLog` fake for unit tests that run without Redis."""

import time
from collections import deque
from typing import TYPE_CHECKING

from skat.table.reacting import (
    REACTION_SHOWN_AT_MOST,
    REACTION_SHOWN_SECONDS,
    REACTION_WINDOW_SECONDS,
    REACTIONS_PER_WINDOW,
    Thrown,
)

if TYPE_CHECKING:
    from collections.abc import Callable


class InMemoryReactionLog:
    """Shared reaction log in process memory for unit tests on a controllable clock."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._tables: dict[str, deque[tuple[float, Thrown]]] = {}
        self._numbers: dict[str, int] = {}
        self._people: dict[str, deque[float]] = {}

    async def throw(  # NOSONAR(S7503) ReactionLog port is async
        self, table_id: str, account_id: str, reaction: str, by_seat: int | None
    ) -> int | None:
        now = self._clock()
        recent = self._people.setdefault(account_id, deque())
        while recent and now - recent[0] >= REACTION_WINDOW_SECONDS:
            recent.popleft()
        if len(recent) >= REACTIONS_PER_WINDOW:
            return None
        recent.append(now)
        number = self._numbers.get(table_id, 0) + 1
        self._numbers[table_id] = number
        shown = self._tables.setdefault(table_id, deque(maxlen=REACTION_SHOWN_AT_MOST))
        shown.append((now, Thrown(number=number, reaction=reaction, by_seat=by_seat)))
        return number

    async def shown(self, table_id: str) -> tuple[Thrown, ...]:  # NOSONAR(S7503) ReactionLog port is async
        now = self._clock()
        return tuple(
            thrown for thrown_at, thrown in self._tables.get(table_id, ()) if now - thrown_at < REACTION_SHOWN_SECONDS
        )
