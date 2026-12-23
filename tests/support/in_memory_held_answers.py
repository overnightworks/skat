"""In-memory `HeldAnswers` fake for unit tests that run without Redis."""

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


class InMemoryHeldAnswers:
    """Held answers in process memory that lapse on a controllable clock, as Redis's expiry lets them lapse."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._answers: dict[str, tuple[frozenset[str], float]] = {}

    async def held(self, session_id: str) -> frozenset[str] | None:  # NOSONAR(S7503) HeldAnswers port is async
        held = self._answers.get(session_id)
        return None if held is None or self._clock() >= held[1] else held[0]

    async def hold(  # NOSONAR(S7503) HeldAnswers port is async
        self, session_id: str, *, groups: frozenset[str], seconds: float
    ) -> None:
        self._answers[session_id] = (groups, self._clock() + seconds)
