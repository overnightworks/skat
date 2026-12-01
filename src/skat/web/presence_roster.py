"""What the pods share about who streams: the port to the leases, one read of them and what an unreadable roster is."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, NoReturn, Protocol

from agents.member import LEASE_SECONDS

from skat.table.rules import Attendance
from skat.web.stream_holder import StreamHolder

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager
    from datetime import timedelta

    from agents.mcp_server import LeaseRoster
    from tandem import Hold, Lapse, Roster


SEEN_FOR_SECONDS: Final = LEASE_SECONDS


class PresenceUnknownError(Exception):
    """Who is present could not be read: nothing is freed, ended or noted on it, for any table."""


class PresenceStoppedError(Exception):
    """The presence stopped before the work was done, so what it would have noted was not written."""


class PresenceUnsettledError(PresenceUnknownError):
    """The roster was read but is unsettled and cannot yet vouch for one table: nothing is freed, ended or noted
    there, and the other tables are unaffected.
    """


class StreamLeases(Protocol):  # pragma: no cover - a port's method bodies are signatures; tandem's `Leases` runs
    """The presence leases the pods share: tandem's `Leases` is its adapter."""

    def kept(self, holder: str, *, every: timedelta) -> AbstractAsyncContextManager[Hold]: ...

    async def live(self) -> Roster: ...

    async def serve_lapses(
        self,
        handle: Callable[[Lapse], Awaitable[None]],  # noqa: V107 the port's parameter names are tandem's
        *,
        every: timedelta,
    ) -> NoReturn: ...


@dataclass(frozen=True)
class AgentHolders:
    """The accounts whose agent lease runs on the platform, from one read; `settled` says whether an account missing
    from it is gone and not lost with a restart of the store.
    """

    accounts: frozenset[str]
    settled: bool

    @classmethod
    def of(cls, roster: LeaseRoster) -> AgentHolders:
        """The accounts of the principals whose lease runs; only Skat's issuer renews in this store, so a principal's
        subject is its account.
        """
        return cls(frozenset(principal.sub for principal in roster.holders), roster.settled)


class SeenGenerations:
    """The generation of each agent's lease that this pod renewed last, kept for one lease span after the renewal it
    came with, so the map holds one entry per agent that called within it; a pod that has no entry treats the next
    renewal as a lease's start. It is a cache the store can always rebuild, not a source of truth.
    """

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._seen: dict[str, tuple[str, float]] = {}

    def starts(self, account_id: str, generation: str) -> bool:
        """Note the renewal and answer whether it began a lease this pod has not seen: its generation is not the one
        noted for the account. Entries whose last renewal is a lease span old are dropped.
        """
        now = self._clock()
        self._seen = {each: seen for each, seen in self._seen.items() if now < seen[1] + SEEN_FOR_SECONDS}
        noted = self._seen.get(account_id)
        self._seen[account_id] = (generation, now)
        return noted is None or noted[0] != generation

    def holds(self, account_id: str, generation: str) -> bool:
        """Whether the last renewal this pod noted for the account carries the generation."""
        noted = self._seen.get(account_id)
        return noted is not None and noted[0] == generation


@dataclass(frozen=True)
class Present:
    """Who streams at which tables on any pod and which agents hold a lease, from one read each; `settled` says
    whether a person or an agent missing from them is gone and not lost with a restart of a store.
    """

    by_table: Mapping[str, frozenset[str]]
    agents: frozenset[str]
    settled: bool

    def at(self, table_id: str) -> Attendance:
        return Attendance(self.by_table.get(table_id, frozenset()), self.agents)

    @classmethod
    def of(cls, roster: Roster, holders: AgentHolders, *, apart_from: StreamHolder | None = None) -> Present:
        """Who the roster lists, leaving out the stream `apart_from`, whose own lease still runs while it closes, and
        the agents `holders` lists; settled when both reads are.
        """
        by_table: dict[str, set[str]] = {}
        for holder in map(StreamHolder.parse, roster.holders):
            if holder != apart_from:
                by_table.setdefault(holder.table_id, set()).add(holder.account_id)
        return cls(
            {table_id: frozenset(accounts) for table_id, accounts in by_table.items()},
            holders.accounts,
            roster.settled and holders.settled,
        )
