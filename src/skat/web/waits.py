"""Which accounts this process has scheduled the pulses of an ask for, per table and version.

`Presence` owns the one `AskClock`. How long a table has waited and the nudges made at it are stored, so every pod
reads the same; what stays here is the claim of an ask's pulses, which each pod schedules for itself. Only the event
loop's thread touches it. A restart forgets every claim.
"""

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Generator

__all__ = ["AskClock"]


@dataclass
class _Pulses:
    version: int
    claimed: set[str] = field(default_factory=set[str])


class AskClock:
    """For whom the pulses of each table's latest version are scheduled in this process.

    Only a higher version replaces a table's entry; a lower one, read by a transaction that began before a newer
    commit, has no claim. A table that ends while one of its views is being read gets no entry from that read, so an
    entry never outlives its table.
    """

    def __init__(self) -> None:
        self._pulses: dict[str, _Pulses] = {}
        self._reading: dict[str, int] = {}
        self._ended_while_reading: set[str] = set()

    @contextmanager
    def reading(self, table_id: str) -> Generator[None]:
        """Around the read of a table's view, from before the store is read until the pulses are claimed."""
        self._reading[table_id] = self._reading.get(table_id, 0) + 1
        try:
            yield
        finally:
            self._reading[table_id] -= 1
            if not self._reading[table_id]:
                del self._reading[table_id]
                self._ended_while_reading.discard(table_id)

    def claim_pulses(self, table_id: str, version: int, account_id: str) -> bool:
        """True once for an account at the table's latest version: the caller schedules its pulses; False for a
        version the entry holds a higher one than and for a table that ended while it was being read.
        """
        if table_id in self._ended_while_reading:
            return False
        pulses = self._pulses.get(table_id)
        if pulses is None or version > pulses.version:
            pulses = self._pulses[table_id] = _Pulses(version)
        if pulses.version != version or account_id in pulses.claimed:
            return False
        pulses.claimed.add(account_id)
        return True

    def is_current(self, table_id: str, version: int) -> bool:
        pulses = self._pulses.get(table_id)
        return pulses is not None and pulses.version == version

    def drop(self, table_id: str) -> None:
        self._pulses.pop(table_id, None)
        if table_id in self._reading:
            self._ended_while_reading.add(table_id)
