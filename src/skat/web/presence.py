import asyncio
import threading
import uuid
from concurrent.futures import CancelledError
from contextlib import AsyncExitStack, contextmanager
from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from typing import TYPE_CHECKING, Final, NoReturn

import structlog
from agents.mcp_server import MemberLeases
from agents.member import MemberFacts
from agents.turn import Principal

from skat.table.rules import NOBODY, Attendance
from skat.web.end_answers import EndAnswers, EndAnswerWatch
from skat.web.presence_commands import Sweep, table_subjects
from skat.web.presence_line import PresenceTimer, TimerRuns
from skat.web.presence_roster import (
    AgentHolders,
    PresenceStoppedError,
    PresenceUnknownError,
    PresenceUnsettledError,
    Present,
    SeenGenerations,
    StreamLeases,
)
from skat.web.reaction_log import ReactionLog
from skat.web.stream_holder import StreamHolder
from skat.web.wakes import Registration, TableTopic, WakeList

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Coroutine, Generator
    from concurrent.futures import Future
    from contextlib import AbstractAsyncContextManager, AbstractContextManager

    from tandem import Lapse
    from webauth.ports import AgentFacts

    from skat.web.presence_commands import AgentLeases, AskPulse, ChairHold, EmptyTable, NextDeal

CHAIR_RELEASE_RETRY_SECONDS: Final = 15
# A pod that dies loses its people from every read once this has passed since their last renewal.
STREAM_LEASE_LASTS: Final = timedelta(seconds=30)
# An open stream renews its lease this often and the pods sweep lapsed leases this often; the leases last longer than
# a renewal, so a pod that dies loses its people within the lease plus one sweep.
STREAM_RENEWAL_EVERY: Final = timedelta(seconds=10)
LAPSE_SWEEP_EVERY: Final = timedelta(seconds=5)
# A worker holding a table's row lock waits this long for the roster before the presence counts it as unknown.
ROSTER_READ_TIMEOUT_SECONDS: Final = 3
ROSTER_READ_FAILED_EVENT: Final = "presence_roster_read.failed"
# Every pod looks for due chair holds and empty tables' ended waits this often, so a chair is freed and an empty table
# ends at most this late.
HOLD_SWEEP_EVERY_SECONDS: Final = 5
# Every pod looks for pauses that are over and asks that fall due this often, so a table is dealt and an agent asked
# again at most this late.
PAUSE_SWEEP_EVERY_SECONDS: Final = 1

log = structlog.get_logger()


@dataclass(frozen=True, kw_only=True)
class PresenceTimers:
    """How long a stream's lease lasts and how often the pods renew it and sweep what is due: the composition root
    passes them in, production runs the defaults, and a test's pods run short ones so that their waits are short.
    A renewal comes more often than the lease lasts.
    """

    stream_lease_lasts: timedelta = STREAM_LEASE_LASTS
    stream_renewal_every: timedelta = STREAM_RENEWAL_EVERY
    lapse_sweep_every: timedelta = LAPSE_SWEEP_EVERY
    hold_sweep_every_seconds: float = HOLD_SWEEP_EVERY_SECONDS


PRODUCTION_TIMERS: Final = PresenceTimers()


@dataclass(frozen=True, eq=False)
class Subscription:
    """One open stream: its account is connected at the table, its wake-list registration wakes it and its lease
    keeps it counted on every pod.
    """

    holder: StreamHolder
    registration: Registration
    lease: AsyncExitStack

    @property
    def table_id(self) -> str:
        return self.holder.table_id

    @property
    def account_id(self) -> str:
        return self.holder.account_id


async def _finished_despite_cancellation(work: Coroutine[object, object, None]) -> None:
    """Run `work` to its end however often the caller is cancelled, then propagate the cancellation."""
    task = asyncio.ensure_future(work)
    cancellation: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.wait((task,))
        except asyncio.CancelledError as cancelled:  # NOSONAR(S7497) re-raised once the work ends
            cancellation = cancelled
    task.result()
    if cancellation is not None:
        raise cancellation


type StandingSignal = Callable[[str, str], Awaitable[None]]
"""Tells the agents seated at a table that their standing may have changed, given the table's id and the account whose
stream arrived or ended; it raises when its read fails.
"""


def _is_here(account_id: str, attendance: Attendance) -> bool:
    """Whether the account streams at the table or is among the agents whose lease runs."""
    return account_id in attendance.streams or account_id in attendance.agents


def _someone_streams(attendance: Attendance) -> bool:
    return bool(attendance.streams)


class Presence:
    """Who is connected to which table on any pod, and when an away member's chair hold runs out.

    Every open stream holds a lease in the roster the pods share, so a read of it sees people across pods and counts
    an account once however many streams it has. The pod's own `_subscriptions` only say which streams to wake and
    when a decision may be due; every decision reads the roster again. The event loop owns every write to the
    subscriptions and makes it under `_state`. Otherwise a worker touches only the write markers and the lease ends,
    all under `_state`: inside a write's guard; it reads the roster before it takes `_state`, from the event loop that
    owns the client. A wake carries no data: a stream that falls behind finds several changes folded into one wake and
    reads the latest state.

    A chair hold is a deadline in the store, on the store's clock, so it outlives the pod that wrote it. A stream that
    was the account's last at the table on any pod, or whose pod cannot read the roster, stores the account's leave
    before its lease ends, even while the presence stops; a stream lapsed on a dead pod and an agent's lapsed lease
    store it too, unless the account is back. A leave that cannot be stored is stored again after
    `CHAIR_RELEASE_RETRY_SECONDS` while the presence runs. An arrival clears the account's hold once its lease has
    started. Every pod sweeps the due holds every `HOLD_SWEEP_EVERY_SECONDS`; the freeing locks the table and the hold,
    and frees the chair only while the roster vouches that the account streams on no pod and holds no agent lease.
    An arrival's clear waits for a freeing in flight.

    The next deal's pause is a deadline in the store too: a hand's end stores it in its own transaction, a stream's
    first view of a passed-in table stores one where none is pending, and a deal that failed is stored as due now.
    Every pod sweeps the pauses every `PAUSE_SWEEP_EVERY_SECONDS`; a pause that is over is dropped under the table's
    row lock and the table dealt when all three are connected then; an unsettled roster that misses a seated person
    keeps it for the next sweep.

    An agent holds no stream: every admitted call of it renews its lease in the store the pods share (agents'
    `MemberLeases`), and while the lease runs the agent counts as present at the tables it sits at
    (`Attendance.agents`, which the table's rule intersects with its occupants). The pod whose renewal began a lease it
    has not seen clears the agent's holds, wakes its tables, notes who is present there and asks for their next deal;
    every pod repeats these acts without harm. A lapse is handed to one pod, which stores the agent's leave at each of
    its tables unless the lease runs again, wakes the streams and notes who is present, so a hold starts as for a
    person and a table with nobody present waits afresh; a lapse that fails, or meets a presence that stopped,
    raises, so it comes back after its claim has run out. A lease lost with the store never lapses, so every
    resync of the wake channel notes the live undealt tables without a wait.

    Since when nobody has been at an undealt table is stored on its row, on the store's clock: creating the table stamps
    it, and a table's last leave, a lease starting or lapsing, a lapsed stream, the first arrival and a resync note
    who is present under the table's row lock (an empty table gets the time, a table someone is at loses it, and one
    someone arrives at after its wait was up ends instead of reviving). Every pod sweeps the tables whose wait is up
    every `HOLD_SWEEP_EVERY_SECONDS`, reading who is present again, so a table that someone is at never ends.

    Every arrival of a stream and every lapse of one, whether it ended with a close or on a dead pod, tells the agents
    seated at a dealt table that their standing may have changed, through `standing_signal`; a signal that fails fails
    the arrival, or raises in the lapse so tandem hands it again.

    The pulse that asks an awaited agent again is a stored deadline too, on the service's clock: every pod sweeps the
    asks whose stored pulse is due, and the service's lock decides which pod tells the agent.

    `reactions` is the one `ReactionLog` on the chair hold's clock; how long a table has waited, who nudged whom and
    when the next ask falls due are stored with the table. The presence drops a table's reactions where its end or
    note answers that the table ended.
    """

    def __init__(
        self,
        hold: ChairHold,
        next_deal: NextDeal,
        empty_table: EmptyTable,
        ask_pulse: AskPulse,
        agents: AgentLeases,
        wakes: WakeList,
        stream_leases: StreamLeases,
        end_answers: EndAnswers,
        standing_signal: StandingSignal,
        timers: PresenceTimers = PRODUCTION_TIMERS,
    ) -> None:
        self._timers = timers
        self._agents = agents
        self._leases = MemberLeases(agents.record, lease_ended=self._agent_lease_ended)
        self._seen_generations = SeenGenerations(hold.clock)
        self._standing_signal = standing_signal
        self._stream_leases = stream_leases
        self.reactions = ReactionLog(hold.clock)
        self._subscriptions: dict[str, list[Subscription]] = {}
        self._wakes = wakes
        self._stopped = False
        self._hold = hold
        self._next_deal = next_deal
        self._empty_table = empty_table
        self._ask_pulse = ask_pulse
        self._timer_runs = TimerRuns()
        self._sweeps = self._sweeps_by_cadence()
        self.end_answer_watch = EndAnswerWatch(
            end_answers,
            hold.clock,
            hold.scheduler.schedule,
            self._timer_runs,
            self.wake_table,
            self.table_ended,
            self.deal_now,
            lambda: self._stopped,
            CHAIR_RELEASE_RETRY_SECONDS,
        )
        self._state = threading.Lock()
        self._writing: set[asyncio.Event] = set()
        self._reads: set[Future[Present]] = set()

    def _sweeps_by_cadence(self) -> tuple[tuple[float, tuple[Sweep, ...]], ...]:
        # Pairs, not a mapping by cadence: two kinds may run at the same cadence.
        return (
            (
                PAUSE_SWEEP_EVERY_SECONDS,
                (
                    Sweep(
                        PresenceTimer.PAUSE_SWEEP,
                        PresenceTimer.NEXT_DEAL,
                        partial(table_subjects, self._next_deal.due),
                        self._deal_after_pause,
                        self.wake_table,
                    ),
                    Sweep(
                        PresenceTimer.ASK_SWEEP,
                        PresenceTimer.ASK_PULSE,
                        partial(table_subjects, self._ask_pulse.due),
                        lambda subject: self._ask_pulse.pulse(subject[0]),
                        self.wake_table,
                    ),
                ),
            ),
            (
                self._timers.hold_sweep_every_seconds,
                (
                    Sweep(
                        PresenceTimer.HOLD_SWEEP,
                        PresenceTimer.CHAIR_RELEASE,
                        self._hold.due,
                        self._free_chair,
                        self.wake_table,
                    ),
                    Sweep(
                        PresenceTimer.EMPTY_SWEEP,
                        PresenceTimer.EMPTY_TABLE_END,
                        partial(table_subjects, self._empty_table.due),
                        self._end_empty,
                        self.table_ended,
                    ),
                ),
            ),
        )

    @property
    def stopped(self) -> bool:
        return self._stopped

    def stop(self) -> None:
        """Wake every open stream to end and cancel every pending check; a later stream ends at once."""
        with self._state:
            self._stopped = True
            reading = list(self._reads)
        for read in reading:
            read.cancel()
        self._hold.scheduler.cancel_all()
        self._wakes.wake_all()

    def writing(self) -> AbstractContextManager[Attendance | None]:
        """The guard of a write the server makes on its own account that asks nobody's presence: enter it on the
        worker once the row is locked, and it yields None once the presence has stopped. `finish_writes` waits for it
        to be left. Call it on the event loop.
        """
        return self._guarded_write(asyncio.get_running_loop(), lambda: NOBODY)

    def wake_table(self, table_id: str) -> None:
        """Tell every stream of a table that a committed write changed its view; call it after the commit."""
        self._wakes.wake(TableTopic(table_id))

    async def attendance(self, table_id: str) -> Attendance:
        """Who is present at the table, the streams on any pod and the agents whose lease runs, from one read; it
        raises when the roster cannot be read.
        """
        return (await self.roster()).at(table_id)

    async def roster(self, *, apart_from: StreamHolder | None = None) -> Present:
        """Who streams at every table on any pod and which agents hold a lease, and whether both are settled, from one
        read made at the same time; the stream `apart_from` is left out. It raises when a roster cannot be read.
        """
        streams, agents = await asyncio.gather(self._stream_leases.live(), self._agent_holders())
        return Present.of(streams, agents, apart_from=apart_from)

    async def _agent_holders(self) -> AgentHolders:
        return AgentHolders.of(await self._leases.live())

    async def serve_lapses(self) -> NoReturn:
        """Store the leave of a stream that lapsed on a pod that did not end it and wake its table, on every pod,
        until cancelled. Every pod serves them; each lapse is claimed by one.
        """
        await self._stream_leases.serve_lapses(self._leave_lapsed, every=self._timers.lapse_sweep_every)

    async def _leave_lapsed(self, lapse: Lapse) -> None:
        """Store the leave only where no hold exists, since tandem queues a lapse for every lease that ends, a close's
        too. The table notes who is present before the lapse is done, since a lapse on a dead pod may have been the last
        stream's end; a leave or a note that fails raises, so tandem hands the lapse again once its claim runs out.
        """
        holder = StreamHolder.parse(lapse.holder)
        if not await self._is_back(holder.table_id, holder.account_id):
            await self._hold.lapse(holder.table_id, holder.account_id)
        self.wake_table(holder.table_id)
        await self._write_presence(holder.table_id)
        await self._standing_signal(holder.table_id, holder.account_id)

    async def _is_back(self, table_id: str, account_id: str) -> bool:
        """Whether the account is here at the table; an unreadable roster says no, and the freeing reads it again."""
        return _is_here(account_id, await self._attendance_or_nobody(table_id))

    @property
    def agent_leases(self) -> MemberLeases:
        """The agents' leases in the store the pods share, which the agent roster reads the agents' facts from."""
        return self._leases

    def serving_agent_leases(self) -> AbstractAsyncContextManager[None]:
        """Hand each lapsed agent lease to this pod's handler while the block runs; every pod enters it once, and each
        lapse is claimed by one. Leave it before `stop`, so that a handler it cuts comes back on a pod that still runs.
        """
        return self._leases.running()

    async def agent_heard(self, account_id: str, facts: AgentFacts) -> None:
        """Renew the agent's lease for one more lease with the facts of its token; call it on the event loop's thread
        for every admitted call of an agent. It raises `PlaceStoreError` when the store fails, and the call does not
        run. A renewal whose generation this pod has not seen is a lease's start: the agent's holds are cleared and its
        tables woken, noted and asked for their next deal, in a timer of its own.
        """
        if self._stopped:
            return
        renewal = await self._leases.renew(
            Principal(iss=self._agents.issuer, sub=account_id), MemberFacts(owner=facts.owner, name=facts.name)
        )
        if self._seen_generations.starts(account_id, renewal.generation):
            self._hold.scheduler.schedule(0, partial(self._settle_start, account_id, renewal.generation))

    async def _settle_start(self, account_id: str, generation: str) -> None:
        """Act on every table the account sits at after its lease started, from one read of them; a failed read is
        retried while the pod's latest renewal of the account still carries the generation.
        """
        if self._stopped or not self._seen_generations.holds(account_id, generation):
            return
        run = self._timer_runs.start(PresenceTimer.LEASE_SETTLE, account_id)
        try:
            table_ids = list(await self._agents.seated_tables(account_id))
        except Exception as failure:
            run.failed(failure)
            self._hold.scheduler.schedule(
                CHAIR_RELEASE_RETRY_SECONDS, partial(self._settle_start, account_id, generation)
            )
            return
        run.succeeded()
        for table_id in table_ids:
            await self._clear_hold(table_id, account_id)
            self.wake_table(table_id)
            self._note_soon(table_id)
            await self.deal_soon(table_id)

    async def _agent_lease_ended(self, principal: Principal, generation: str) -> None:
        """Store the leave of an agent whose lease lapsed at every table it sits at, note who is present there and wake
        the streams, on the one pod the store handed the lapse to; the agent's holds are stored where it has none. An
        agent whose lease runs again, under another generation or after the store lost its data, has not left, and
        nothing is stored for it. A failure, or a presence that stopped, raises, so the store hands the lapse again
        once its claim has run out; what was stored before is not stored twice.

        The lapse and the lease's return race, so the freeing's and the note's reads of who is present under the table's
        row lock decide whether the chair is freed and the table waits; the generation read is only a shortcut.
        """
        account_id = principal.sub
        run = self._timer_runs.start(PresenceTimer.LEASE_LAPSE, account_id)
        table_ids: list[str] = []
        try:
            standing = await self._leases.state(principal)
            if not standing.holds or standing.generation == generation:
                table_ids = list(await self._agents.seated_tables(account_id))
            for table_id in table_ids:
                await self._hold.lapse(table_id, account_id)
                self.wake_table(table_id)
                await self._write_presence(table_id)
            if self._stopped:
                raise PresenceStoppedError
        except Exception as failure:
            run.failed(failure)
            raise
        run.succeeded({"table_count": len(table_ids)})

    async def subscribe(self, table_id: str, account_id: str, wake: Callable[[], None]) -> Subscription:
        """Register before the stream reads its view, so a change after this call wakes it.

        The stream's lease starts before the account's hold is cleared, the first stream's note and the arrival's wake,
        so each of them reads the roster with this stream in it; a lease that cannot start fails the arrival. The clear
        waits for a freeing of the chair in flight, so the first view shows what it did; a clear that fails is logged
        and fails nothing, since the freeing reads this stream in the roster and keeps the chair. The standing signal
        goes out last, so an agent that reads its standing then finds this stream in the roster.
        """
        registration = self._wakes.register([TableTopic(table_id)], wake)
        lease = AsyncExitStack()
        try:
            already_connected = account_id in (await self._attendance_or_nobody(table_id)).streams
            holder = StreamHolder(table_id, account_id, uuid.uuid4().hex)
            await lease.enter_async_context(
                self._stream_leases.kept(holder.encoded(), every=self._timers.stream_renewal_every)
            )
        except BaseException:
            self._wakes.unregister(registration)
            raise
        subscription = Subscription(holder, registration, lease)
        with self._state:
            self._subscriptions.setdefault(table_id, []).append(subscription)
            first = len(self._subscriptions[table_id]) == 1
        try:
            await self._clear_hold(table_id, account_id)
            ended = first and await self._empty_table.note(
                table_id, self._connected_while_writing(table_id, asyncio.get_running_loop())
            )
            await self._standing_signal(table_id, account_id)
        except BaseException:
            await self.close(subscription)
            if table_id in self._subscriptions:
                self._note_soon(table_id)
            raise
        if ended:
            self.table_ended(table_id)
        if not already_connected:
            self._wakes.wake(TableTopic(table_id), sparing=registration)
        return subscription

    async def _clear_hold(self, table_id: str, account_id: str) -> None:
        run = self._timer_runs.start(PresenceTimer.HOLD_CLEAR, table_id, account_id, table_id=table_id)
        try:
            await self._hold.clear(table_id, account_id)
        except Exception as failure:
            run.failed(failure)
        else:
            run.succeeded()

    async def _attendance_or_nobody(self, table_id: str) -> Attendance:
        """Who is present at the table, or nobody when the roster cannot be read: the arrival then wakes the others,
        which costs a read and shows nothing wrong.
        """
        try:
            return await self.attendance(table_id)
        except Exception as failure:
            log.warning(ROSTER_READ_FAILED_EVENT, error_type=type(failure).__name__)
            return NOBODY

    def unsubscribe(self, subscription: Subscription) -> bool:
        """Drop the stream's registration and its place in this process at once; true when it was still there.
        `close` follows it with everything that awaits.
        """
        remaining = self._subscriptions.get(subscription.table_id, [])
        if subscription not in remaining:
            return False
        self._wakes.unregister(subscription.registration)
        with self._state:
            remaining.remove(subscription)
            if not remaining:
                del self._subscriptions[subscription.table_id]
        return True

    async def close(self, subscription: Subscription) -> None:
        """End a stream: drop it here at once, then run to the end, even when the caller is cancelled, what awaits.

        When it was the account's last stream at the table on any pod, its leave is stored while its lease still
        counts it, so the hold is stored before the absence starts, and the table's streams are woken once the lease
        has ended.
        """
        if self.unsubscribe(subscription):
            await _finished_despite_cancellation(self._finish_close(subscription))

    async def _finish_close(self, subscription: Subscription) -> None:
        table_id, account_id = subscription.table_id, subscription.account_id
        left = not any(each.account_id == account_id for each in self._subscriptions.get(table_id, []))
        if left and not await self._streams_elsewhere(subscription.holder):
            await self._store_leave(table_id, account_id)
        try:
            await subscription.lease.aclose()
        except Exception as failure:
            # The failure's message may carry the account id, so only its type is logged.
            log.error("stream_close.failed", table_id=table_id, error_type=type(failure).__name__)
        if left:
            self.wake_table(table_id)
        if table_id not in self._subscriptions:
            self._note_soon(table_id)

    async def _streams_elsewhere(self, holder: StreamHolder) -> bool:
        """Whether another stream of the account watches the table on any pod, so that its leave waits for the last
        one; an unreadable roster says no, which stores the leave the freeing reads the roster against again.
        """
        try:
            present = await self.roster(apart_from=holder)
        except Exception as failure:
            log.warning(ROSTER_READ_FAILED_EVENT, error_type=type(failure).__name__)
            return False
        return holder.account_id in present.at(holder.table_id).streams

    async def _store_leave(self, table_id: str, account_id: str) -> None:
        """Store the account's leave; a failure is logged and the leave stored again later while the presence runs."""
        run = self._timer_runs.start(PresenceTimer.LEAVE_WRITE, table_id, account_id, table_id=table_id)
        try:
            await self._hold.leave(table_id, account_id)
        except Exception as failure:
            run.failed(failure)
            if not self._stopped:
                self._hold.scheduler.schedule(
                    CHAIR_RELEASE_RETRY_SECONDS, partial(self._store_leave_again, table_id, account_id)
                )
            return
        run.succeeded()

    async def _store_leave_again(self, table_id: str, account_id: str) -> None:
        if not await self._is_back(table_id, account_id):
            await self._store_leave(table_id, account_id)

    def start_sweeps(self) -> None:
        """Act on the stored deadlines that are due, each kind at its cadence while the presence runs: the pauses and
        the asks' pulses every `PAUSE_SWEEP_EVERY_SECONDS`, the holds and the empty waits every
        `HOLD_SWEEP_EVERY_SECONDS`.
        """
        for every, sweeps in self._sweeps:
            self._hold.scheduler.schedule(every, partial(self._sweep_every, every, sweeps))

    async def _sweep_every(self, every: float, sweeps: tuple[Sweep, ...]) -> None:
        try:
            for sweep in sweeps:
                await self._sweep(sweep)
        finally:
            if not self._stopped:
                self._hold.scheduler.schedule(every, partial(self._sweep_every, every, sweeps))

    async def _sweep(self, sweep: Sweep) -> None:
        """Decide each due subject; an unreadable roster ends the sweep, an unsettled one skips just that subject."""
        run = self._timer_runs.start(sweep.sweep_timer)
        try:
            due = list(await sweep.due())
        except Exception as failure:
            run.failed(failure)
            return
        run.succeeded()
        for subject in due:
            table_id = subject[0]
            run = self._timer_runs.start(sweep.step_timer, *subject, table_id=table_id)
            try:
                changed = await sweep.step(subject)
            except PresenceUnknownError as failure:
                run.failed(failure)
                if isinstance(failure, PresenceUnsettledError):
                    continue
                return
            except Exception as failure:
                run.failed(failure)
                continue
            run.succeeded()
            if changed:
                sweep.changed(table_id)

    async def _free_chair(self, subject: tuple[str, ...]) -> bool:
        table_id, account_id = subject
        return await self._hold.free_chair(
            table_id, account_id, self._absent_while_freeing(table_id, account_id, asyncio.get_running_loop())
        )

    async def _deal_after_pause(self, subject: tuple[str, ...]) -> bool:
        (table_id,) = subject
        loop = asyncio.get_running_loop()

        def connected_for(seated: frozenset[str]) -> AbstractContextManager[Attendance | None]:
            # The pause is dropped even when nothing is dealt, so an unsettled roster must list everyone seated.
            return self._connected_while_writing(
                table_id, loop, vouches=lambda listed: seated <= listed.streams | listed.agents
            )

        return await self._next_deal.after_pause(table_id, connected_for)

    async def _end_empty(self, subject: tuple[str, ...]) -> bool:
        (table_id,) = subject
        return await self._empty_table.end(
            table_id, self._connected_while_writing(table_id, asyncio.get_running_loop())
        )

    def note_unstamped_tables_soon(self) -> None:
        """At every resync of the wake channel, note who is present at every live undealt table with no wait started: an
        agent's lease lost with the store never lapses, so only the roster says whether anyone is at such a table. Call
        it on the event loop's thread.
        """
        self._hold.scheduler.schedule(0, self._note_unstamped_tables)

    async def _note_unstamped_tables(self) -> None:
        """A failed read is logged and read again after `CHAIR_RELEASE_RETRY_SECONDS` while the presence runs, and a
        failed note is retried.
        """
        try:
            unstamped = list(await self._empty_table.unstamped())
        except Exception as failure:
            log.error("unstamped_tables_read.failed", error_type=type(failure).__name__)
            if not self._stopped:
                self._hold.scheduler.schedule(CHAIR_RELEASE_RETRY_SECONDS, self._note_unstamped_tables)
            return
        for table_id in unstamped:
            self._note_soon(table_id)

    def chair_taken(self, table_id: str) -> None:
        """A command opened a table or seated someone at it; call it on the event loop's thread after the commit.

        Where no stream is open and an agent lease runs, the lease may have joined the table without any stream
        changing, so who is present is noted on the table's row.
        """
        self._note_where_a_lease_may_count(table_id)

    def chair_freed(self, table_id: str) -> None:
        """A command freed a chair; call it on the event loop's thread after the commit.

        Where no stream is open and an agent lease runs, the chair may have been the only one a lease made present, so
        who is present is noted on the table's row. With no lease running, only a stream makes anyone present.
        """
        self._note_where_a_lease_may_count(table_id)

    def _note_where_a_lease_may_count(self, table_id: str) -> None:
        if table_id not in self._subscriptions:
            self._hold.scheduler.schedule(0, partial(self._note_if_a_lease_runs, table_id))

    async def _note_if_a_lease_runs(self, table_id: str) -> None:
        """An unreadable lease roster notes nothing: the sweeps and the next resync note the table."""
        try:
            leases = await self._agent_holders()
        except Exception as failure:
            log.warning(ROSTER_READ_FAILED_EVENT, error_type=type(failure).__name__)
            return
        if leases.accounts:
            await self._note_presence(table_id)

    async def deal_after_hand(self, table_id: str, *, passed_in: bool, result: bool) -> None:
        """Ask for a table's next deal once its hand has ended: a passed-in hand keeps its pause, so „Eingepasst“
        stays readable, and a result asks now, the ready marks deciding.
        """
        if passed_in:
            await self.deal_soon(table_id)
        if result:
            await self.deal_now(table_id)

    async def deal_soon(self, table_id: str) -> None:
        """Start the pause before a table's next deal where none is pending: a request during a pending one neither
        cuts nor stretches it. A failure is logged; the next view or lease start of the table asks again.
        """
        if self._stopped:
            return
        await self._store_deal(table_id, self._next_deal.pause)

    async def deal_now(self, table_id: str) -> None:
        """Ask for a table's next deal with no pause; the table's own rule decides under its row lock.

        A failure of any kind, not only a failed roster read, is logged and stored as the deal due now, which the next
        sweep of any pod asks for again.
        """
        run = self._timer_runs.start(PresenceTimer.NEXT_DEAL, table_id, table_id=table_id)
        try:
            dealt = await self._next_deal.deal(
                table_id,
                self._connected_while_writing(table_id, asyncio.get_running_loop(), vouches=lambda _listed: True),
            )
        except Exception as failure:
            run.failed(failure)
            await self._store_deal(table_id, self._next_deal.defer)
            return
        run.succeeded()
        if dealt:
            self.wake_table(table_id)

    async def _store_deal(self, table_id: str, store: Callable[[str], Awaitable[None]]) -> None:
        run = self._timer_runs.start(PresenceTimer.NEXT_DEAL_WRITE, table_id, table_id=table_id)
        try:
            await store(table_id)
        except Exception as failure:
            run.failed(failure)
        else:
            run.succeeded()

    def _note_soon(self, table_id: str, delay_seconds: float = 0) -> None:
        if self._stopped:
            return
        self._hold.scheduler.schedule(delay_seconds, partial(self._note_presence, table_id))

    async def _note_presence(self, table_id: str) -> None:
        """Store who is present now; a failure is retried while the presence runs."""
        try:
            await self._write_presence(table_id)
        except Exception:
            self._note_soon(table_id, CHAIR_RELEASE_RETRY_SECONDS)

    async def _write_presence(self, table_id: str) -> None:
        """Store who is present now, read once the row is locked; a failure is logged and raised."""
        run = self._timer_runs.start(PresenceTimer.EMPTY_SINCE_WRITE, table_id, table_id=table_id)
        try:
            ended = await self._empty_table.note(
                table_id, self._connected_while_writing(table_id, asyncio.get_running_loop())
            )
        except Exception as failure:
            run.failed(failure)
            raise
        run.succeeded()
        if ended:
            self.table_ended(table_id)

    def table_ended(self, table_id: str) -> None:
        """Drop the table's reactions and wake its streams, once its end is committed."""
        self.reactions.drop(table_id)
        self.wake_table(table_id)

    def _absent_while_freeing(
        self, table_id: str, account_id: str, loop: asyncio.AbstractEventLoop
    ) -> AbstractContextManager[bool | None]:
        """Enter on a worker once it holds the table and the hold: yields whether the account is gone, and None once
        stopped. The account is gone when, by the roster, it is not here (`_is_here`).
        An unreadable roster raises `PresenceUnknownError`, one unsettled without the account `PresenceUnsettledError`;
        neither frees anything. The exit runs on the worker after the commit, so `finish_writes` outlives its task.
        """

        connected = self._connected_while_writing(table_id, loop, vouches=partial(_is_here, account_id))
        return _absent_from(connected, partial(_is_here, account_id))

    def _connected_while_writing(
        self,
        table_id: str,
        loop: asyncio.AbstractEventLoop,
        *,
        vouches: Callable[[Attendance], bool] = _someone_streams,
    ) -> AbstractContextManager[Attendance | None]:
        """Enter on a worker once it holds the table: yields who is present then, and None once stopped.

        The roster is read before `_state` is taken. One that cannot be read raises `PresenceUnknownError`, an
        unsettled one whose listing `vouches` rejects (by default: nobody) `PresenceUnsettledError`.
        The exit runs on the worker after the commit, so `finish_writes` outlives a cancelled event-loop task.
        """

        def attendance_at_the_table() -> Attendance | None:
            present = self._present_from_worker(loop)
            if present is None:
                return None
            if not (present.settled or vouches(present.at(table_id))):
                raise PresenceUnsettledError
            return present.at(table_id)

        return self._guarded_write(loop, attendance_at_the_table)

    @contextmanager
    def _guarded_write(
        self,
        loop: asyncio.AbstractEventLoop,
        read_connected: Callable[[], Attendance | None],
    ) -> Generator[Attendance | None]:
        committing = asyncio.Event()
        connected_before = read_connected()
        with self._state:
            running = connected_before is not None and not self._stopped
            connected = connected_before if running else None
            if running:
                self._writing.add(committing)
        try:
            yield connected
        finally:
            if running:
                with self._state:
                    self._writing.discard(committing)
                loop.call_soon_threadsafe(committing.set)

    def _present_from_worker(self, loop: asyncio.AbstractEventLoop) -> Present | None:
        """Read the roster from a worker that holds a table's row lock, on the event loop that owns the client, and
        give up after `ROSTER_READ_TIMEOUT_SECONDS`: a read that fails or stalls is an unknown presence. The answer is
        None once the presence has stopped, which cancels a read in flight: its loop may end before it answers.
        """
        with self._state:
            if self._stopped:
                return None
            reading = asyncio.run_coroutine_threadsafe(self.roster(), loop)
            self._reads.add(reading)
        try:
            return reading.result(ROSTER_READ_TIMEOUT_SECONDS)
        except CancelledError:
            return None
        except Exception as failure:
            reading.cancel()
            raise PresenceUnknownError from failure
        finally:
            with self._state:
                self._reads.discard(reading)

    async def finish_writes(self) -> None:
        """Wait until every freeing, deal or end that read its accounts has ended its transaction; call it after
        `stop`.
        """
        with self._state:
            writing = list(self._writing)
        for committing in writing:
            await committing.wait()


@contextmanager
def _absent_from(
    connected: AbstractContextManager[Attendance | None], is_here: Callable[[Attendance], bool]
) -> Generator[bool | None]:
    with connected as accounts:
        yield None if accounts is None else not is_here(accounts)
