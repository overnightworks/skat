import asyncio
import selectors
from concurrent.futures import ThreadPoolExecutor

from skat.table.records import TableId
from skat.web.streams import SourceMessage, TableSource, stream_messages
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH, TableAnswer
from tests.support.in_memory_reactions import InMemoryReactionLog
from tests.support.seated_tables import OPENER

ALLOWED_SECONDS = 2
NO_HEARTBEAT_SECONDS = 3600
SHORT_HEARTBEAT_SECONDS = 0.01


def reader(service, table_id):
    async def read_view(actor, attendance):
        return service.view(actor, table_id, attendance)

    return read_view


def version_reader(service, table_id):
    async def read_version():
        versions = service.table_versions([TableId(table_id)])
        return versions[0] if versions else None

    return read_version


def leased_reader(service, table_id):
    async def read_leased(agents):
        return frozenset(seat.account_id for seat in service.leased_seats([TableId(table_id)], agents))

    return read_leased


def admitting(actor):
    async def admitted():
        return actor

    return admitted


def stream_of(
    presence,
    service,
    actor,
    table_id,
    admit=None,
    heartbeat_seconds=NO_HEARTBEAT_SECONDS,
    read_view=None,
    more_sources=(),
    reactions=None,
):
    table = TableSource(
        presence,
        reactions or InMemoryReactionLog(),
        read_view or reader(service, table_id),
        version_reader(service, table_id),
        leased_reader(service, table_id),
        table_id,
        actor.account_id,
    )
    return stream_messages(
        [table, *more_sources], admit or admitting(actor), lambda: presence.stopped, heartbeat_seconds=heartbeat_seconds
    )


def run_on_a_loop_of_its_own(scenario, loop_factory=None):
    """A thread of its own keeps the loop apart from one that a browser driver left running in this one."""
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, scenario, loop_factory=loop_factory).result()


class _SkippingSelector(selectors.DefaultSelector):
    """Never waits for a timer: it moves `now` on by the wait asked for, and by a tick where no wait is asked for."""

    TICK_SECONDS = 0.001
    now = 0.0

    def select(self, timeout=None):
        if timeout is None:
            return super().select()
        self.now += max(timeout, self.TICK_SECONDS)
        return super().select(0)


class VirtualTimeLoop(asyncio.SelectorEventLoop):
    """A loop on a clock of its own, so that how long one thing takes against another does not depend on the machine's
    speed: while nothing is ready to run it moves at once up to the next timer, and each pass with something ready
    moves it by a tick, so that a task that spins still reaches a timeout. Only for a scenario that uses no thread:
    time would not wait for one.
    """

    def __init__(self):
        self._clock = _SkippingSelector()
        super().__init__(self._clock)

    def time(self):
        return self._clock.now


async def next_view(stream):
    """The next view; the idle heartbeats before it send no view and are passed over."""
    async with asyncio.timeout(ALLOWED_SECONDS):
        while True:
            item = await anext(stream)
            if isinstance(item, SourceMessage):
                return TableAnswer.model_validate_json(item.data)


async def next_item(stream):
    """The next item of the stream, a view or a heartbeat marker, within the allowed time."""
    async with asyncio.timeout(ALLOWED_SECONDS):
        return await anext(stream)


class Admission:
    """An admission that answers from a script: True admits `actor`, False refuses, an exception is raised."""

    def __init__(self, *answers, then=True, actor=OPENER):
        self.answers = list(answers)
        self.then = then
        self.actor = actor
        self.asked = 0

    async def __call__(self):
        self.asked += 1
        answer = self.answers.pop(0) if self.answers else self.then
        if isinstance(answer, Exception):
            raise answer
        return self.actor if answer else None


class EventsRoute:
    """The base of a test class that reads a table's event stream."""

    def events(self, table_id):
        return f"{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}"
