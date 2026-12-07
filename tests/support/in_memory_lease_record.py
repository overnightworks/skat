import asyncio
import itertools
import time
from functools import partial
from typing import TYPE_CHECKING

from agents.mcp_server import LeaseRenewal, LeaseRoster, LeaseStanding
from agents.mcp_server.memory_place_store import InMemoryPlaceStore
from agents.mcp_server.redis_place_store import CLAIM_FOR
from agents.member import LEASE_SECONDS

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Collection, Mapping

    from agents.member import MemberFacts
    from agents.turn import Principal


class InMemoryLeaseRecord:
    """agents' `LeaseRecord` as the pods that share this object see it: a lease runs `LEASE_SECONDS` from its latest
    renewal on `clock`, under a generation that is new at every start, and its facts last as long.

    A lease ends where `store_timer(delay, action)`, a timer of the store that runs the async `action` after `delay`
    seconds of `clock`, finds it unrenewed, or lazily at a read when there is none. Its lapse is handed to the handler
    `serve_lapses` holds as it ends, or queued in `lapses` while `holds_lapses` is set or no handler is held.
    `hand_over` hands each queued lapse again. A lapse whose handler raised stays queued, with the failure in
    `handler_failures`, and is handed again after the store's claim `CLAIM_FOR` where there is a timer.
    `settled` is what the roster answers and `lost_its_data` makes a lease that does not run read as holding with no
    generation, as a store that lost its data does.

    The failures to come are listed in `renewing_fails`, which a renewal raises from, and `reading_fails`, which a read
    of the facts or of the roster raises from.
    """

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        store_timer: Callable[[float, Callable[[], Awaitable[None]]], None] | None = None,
    ) -> None:
        self._clock = clock
        self._store_timer = store_timer
        self._leases: dict[Principal, tuple[str, float]] = {}
        self._facts: dict[Principal, MemberFacts] = {}
        self._generations = itertools.count(1)
        self._handler: Callable[[Principal, str], Awaitable[None]] | None = None
        self.settled = True
        self.lost_its_data = False
        self.holds_lapses = False
        self.lapses: list[tuple[Principal, str]] = []
        self.handler_failures: list[Exception] = []
        self.renewing_fails: list[Exception] = []
        self.reading_fails: list[Exception] = []

    def _running(self, principal: Principal) -> tuple[str, float] | None:
        lease = self._leases.get(principal)
        return lease if lease is not None and self._clock() < lease[1] else None

    def _read(self) -> None:
        if self.reading_fails:
            raise self.reading_fails.pop(0)

    async def renew(self, principal: Principal, facts: MemberFacts) -> LeaseRenewal:
        if self.renewing_fails:
            raise self.renewing_fails.pop(0)
        running = self._running(principal)
        generation = f"generation-{next(self._generations)}" if running is None else running[0]
        self._leases[principal] = (generation, self._clock() + LEASE_SECONDS)
        self._facts[principal] = facts
        if running is None and self._store_timer is not None:
            self._store_timer(LEASE_SECONDS, partial(self._ended_unless_renewed, principal, generation))
        return LeaseRenewal(started=running is None, generation=generation)

    def lose_leases(self) -> None:
        """Every lease and its facts are gone without a lapse, as after a store lost them."""
        self._leases.clear()
        self._facts.clear()

    async def facts(self, principals: Collection[Principal]) -> Mapping[Principal, MemberFacts]:
        self._read()
        return {principal: self._facts[principal] for principal in principals if self._running(principal)}

    async def state(self, principal: Principal) -> LeaseStanding:
        running = self._running(principal)
        if running is None:
            return LeaseStanding(holds=self.lost_its_data, generation=None)
        return LeaseStanding(holds=True, generation=running[0])

    async def live(self) -> LeaseRoster:
        self._read()
        return LeaseRoster(frozenset(each for each in self._leases if self._running(each)), self.settled)

    async def serve_lapses(self, handle: Callable[[Principal, str], Awaitable[None]]) -> None:
        self._handler = handle
        try:
            await self.hand_over()
            await asyncio.Event().wait()
        finally:
            self._handler = None

    async def hand_over(self) -> None:
        """Hand every queued lapse to the handler, if one is held."""
        if self._handler is None:
            return
        for lapse in list(self.lapses):
            self.lapses.remove(lapse)
            try:
                await self._handler(*lapse)
            except Exception as failure:
                self.lapses.append(lapse)
                self.handler_failures.append(failure)
                if self._store_timer is not None:
                    self._store_timer(CLAIM_FOR.total_seconds(), self.hand_over)

    async def _ended_unless_renewed(self, principal: Principal, generation: str) -> None:
        lease = self._leases.get(principal)
        if lease is None or lease[0] != generation:
            return
        remaining = lease[1] - self._clock()
        if remaining > 0 and self._store_timer is not None:
            self._store_timer(remaining, partial(self._ended_unless_renewed, principal, generation))
            return
        del self._leases[principal]
        self.lapses.append((principal, generation))
        if not self.holds_lapses:
            await self.hand_over()


class InMemoryAgentPlace(InMemoryLeaseRecord, InMemoryPlaceStore):
    """The agents' place as the pods that share this object see it: the library's in-memory place store, which lists
    what listens and what changed, with the lease record beside it; the lease record comes first because the library's
    store keeps leases of its own, which these tests drive through the record's timers and failures instead.
    """

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        store_timer: Callable[[float, Callable[[], Awaitable[None]]], None] | None = None,
    ) -> None:
        InMemoryPlaceStore.__init__(self)
        InMemoryLeaseRecord.__init__(self, clock, store_timer)
