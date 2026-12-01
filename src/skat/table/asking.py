"""A seat the table waits for is asked again after a pause: how many asks are due after a wait, when the next ones
fall due, and the revision of a seat's view that carries them. A wait counts from the time the table's version last
changed, which the table stores.

The revision is the table's version times a fixed base plus the count of asks. The table's version never moves for an
ask, so a command's version guard and a person's stream are as before. The base is larger than the cap on asks, so the
revisions of two versions never meet. A seat the table waits for nothing from reads the one resting revision, which no
version reaches: the first version is 1.
"""

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from datetime import datetime

__all__ = [
    "ASKS_AGAIN",
    "ASK_AGAIN_AFTER",
    "ASK_SLOTS",
    "RESTING_REVISION",
    "ask_delays",
    "asks_due",
    "revision_of",
]

ASK_AGAIN_AFTER: Final = 60.0
"""Seconds the table waits for a seat at one version before the seat is asked once more."""

ASKS_AGAIN: Final = 2
"""How many times at most a seat is asked again at one version."""

ASK_SLOTS: Final = 16
"""The revisions one version owns: the asks and room for more."""

RESTING_REVISION: Final = 0
"""The revision of a seat's view at every version that waits for nothing from the seat."""


def asks_due(waiting_since: datetime, now: datetime) -> int:
    """The asks due for a seat the table has waited for since `waiting_since`."""
    waited = (now - waiting_since).total_seconds()
    return min(ASKS_AGAIN, max(0, int(waited // ASK_AGAIN_AFTER)))


def ask_delays(waiting_since: datetime, now: datetime) -> tuple[float, ...]:
    """The seconds from `now` until each ask that is not due yet, the nearest first."""
    waited = (now - waiting_since).total_seconds()
    delays = (ask * ASK_AGAIN_AFTER - waited for ask in range(1, ASKS_AGAIN + 1))
    return tuple(delay for delay in delays if delay > 0)


def revision_of(version: int, asks: int) -> int:
    """The revision of a seat's view at the table's `version` after `asks` asks."""
    return version * ASK_SLOTS + asks
