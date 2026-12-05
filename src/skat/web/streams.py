import asyncio
import hashlib
import logging
import weakref
from collections import Counter
from contextlib import AsyncExitStack
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from logline import StepTimer
from starlette.concurrency import run_in_threadpool
from webauth.config import installed_web_auth_config
from webauth.dependencies import ConnectionRefusal, admit_session, session_id_from_request

from skat.table.records import TableId
from skat.table.rules import NOBODY
from skat.web.mcp import Exclusion, excluded
from skat.web.routes import READ_METHODS
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH, actor_for, actor_of, answer_of

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
    from datetime import datetime

    from webauth.ports import SessionRecordStore

    from skat.table.reacting import ReactionLog, Thrown
    from skat.table.records import Actor
    from skat.table.rules import Attendance
    from skat.table.service import TableService
    from skat.table.transactions import TableVersion
    from skat.table.views import TableView
    from skat.web.presence import Presence, Subscription

_LOGGER = logging.getLogger(__name__)

EVENT_STREAM: Final = "text/event-stream"
STREAM_HEADERS: Final = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
# A comment line is ignored by every event source; it keeps an idle stream's bytes moving past an edge's read timeout.
HEARTBEAT_COMMENT: Final = ": \n\n"


@dataclass(frozen=True)
class IdleHeartbeat:
    """What a stream yields for a heartbeat that passed with no change to send: a comment line, no view."""


IDLE_HEARTBEAT: Final = IdleHeartbeat()


class StreamEvent(StrEnum):
    """The names a stream gives its events; a client listens by name."""

    MINE = "mine"
    OPEN = "open"
    ATTENTION = "attention"


@dataclass(frozen=True)
class SourceMessage:
    """The whole state of one source as the stream sends it, under the event's name when it has one; `last` ends the
    stream after it.
    """

    data: str
    event: StreamEvent | None = None
    last: bool = False


class StreamSource(Protocol):  # pragma: no cover - a port's method bodies are signatures; the sources run
    async def open(self, wake: Callable[[], None]) -> None:
        """Register `wake` for every change of this source's state; the stream reads only after this returns."""
        ...

    async def read(self, actor: Actor) -> SourceMessage:
        """The whole state for `actor`."""
        ...

    async def moved(self, actor: Actor, /) -> bool:
        """Whether the state may differ from the last `read`, asked without reading it: a heartbeat reads again only a
        source that answers true. It answers true for a state it cannot tell is the same, and false only for one that
        it knows is.
        """
        ...

    async def close(self) -> None:
        """Give up what `open` took: drop its registration at once, then run to the end whatever awaits, even when the
        stream is cancelled.
        """
        ...


def message_of(item: SourceMessage | IdleHeartbeat) -> str:
    if isinstance(item, IdleHeartbeat):
        return HEARTBEAT_COMMENT
    named = "" if item.event is None else f"event: {item.event}\n"
    return f"{named}data: {item.data}\n\n"


def _table_message(view: TableView, reactions: Sequence[Thrown]) -> SourceMessage:
    return SourceMessage(answer_of(view, reactions).model_dump_json(), last=view.ended is not None)


class TableSource:
    """The table view of one account as a stream source: it asks for the next deal with its first view."""

    def __init__(
        self,
        presence: Presence,
        reactions: ReactionLog,
        read_view: Callable[[Actor, Attendance], Awaitable[TableView | None]],
        read_version: Callable[[], Awaitable[TableVersion | None]],
        read_leased: Callable[[frozenset[str]], Awaitable[frozenset[str]]],
        table_id: str,
        account_id: str,
    ) -> None:
        self._presence = presence
        self._reactions = reactions
        self._read_view = read_view
        self._read_version = read_version
        self._read_leased = read_leased
        self._table_id = table_id
        self._account_id = account_id
        self._subscription: Subscription | None = None
        self._first_read = True
        self._read_standing: (
            tuple[int, tuple[datetime, ...], tuple[datetime, ...], frozenset[str], frozenset[str]] | None
        ) = None

    async def open(self, wake: Callable[[], None]) -> None:
        self._subscription = await self._presence.subscribe(self._table_id, self._account_id, wake)

    async def read(self, actor: Actor) -> SourceMessage:
        attendance = await self._presence.attendance(self._table_id)
        leased = await self._read_leased(attendance.agents)
        # Read before the view, so a statement or nudge made after it makes the next heartbeat read again.
        stamp = await self._read_version()
        stated = () if stamp is None else stamp.turn_statement_times
        nudged = () if stamp is None else stamp.nudge_times
        view = await self._read_view(actor, attendance)
        if view is None:
            message = f"table {self._table_id} vanished while a stream watched it"
            raise RuntimeError(message)
        reactions = () if view.ended is not None else await self._reactions.shown(self._table_id)
        self._read_standing = (view.version, stated, nudged, attendance.streams, leased)
        if self._first_read and view.ended is None:
            await self._ask_for_next_deal(view)
        self._first_read = False
        return _table_message(view, reactions)

    async def moved(self, _actor: Actor, /) -> bool:
        current = await self._read_version()
        if current is None:
            return True
        attendance = await self._presence.attendance(self._table_id)
        standing = (
            current.version,
            current.turn_statement_times,
            current.nudge_times,
            attendance.streams,
            await self._read_leased(attendance.agents),
        )
        return standing != self._read_standing

    async def close(self) -> None:
        assert self._subscription is not None  # noqa: S101 - narrows the type; the loop closes only an opened source
        await self._presence.close(self._subscription)

    async def _ask_for_next_deal(self, view: TableView) -> None:
        await self._presence.deal_after_hand(
            self._table_id, passed_in=view.passed_in is not None, result=view.result is not None
        )


def _digest_of(message: SourceMessage) -> bytes:
    return hashlib.blake2b(message.data.encode(), digest_size=16).digest()


async def _wait_for_wake_or_deadline(changed: asyncio.Event, deadline: float) -> bool:
    """Wait for a wake or the deadline; true once the deadline has passed."""
    loop = asyncio.get_running_loop()
    try:
        await asyncio.wait_for(changed.wait(), max(deadline - loop.time(), 0))
    except TimeoutError:
        return True
    return loop.time() >= deadline


def _wake_of(index: int, unread: list[bool], changed: asyncio.Event) -> Callable[[], None]:
    def wake() -> None:
        unread[index] = True
        changed.set()

    return wake


async def _changed_messages(
    sources: Sequence[StreamSource],
    actor: Actor,
    unread: list[bool],
    sent_digests: list[bytes | None],
    *,
    read_all: bool,
) -> list[SourceMessage]:
    """The reads, in the sources' order, that differ from the last one sent; a `last` message is the final one.

    A woken source is read. With `read_all`, which a heartbeat sets, a source is read only when it says it moved.
    """
    changed: list[SourceMessage] = []
    for index, source in enumerate(sources):
        if not (unread[index] or (read_all and await source.moved(actor))):
            continue
        unread[index] = False
        message = await source.read(actor)
        digest = _digest_of(message)
        if digest == sent_digests[index]:
            continue
        sent_digests[index] = digest
        changed.append(message)
        if message.last:
            break
    return changed


async def _closed_all(opened: Sequence[StreamSource]) -> None:
    """Close every opened source, though one's close is cancelled or fails; such an exception then propagates."""
    async with AsyncExitStack() as closing:
        for source in opened:
            closing.push_async_callback(source.close)


async def stream_messages(
    sources: Sequence[StreamSource],
    admit: Callable[[], Awaitable[Actor | None]],
    stopped: Callable[[], bool],
    *,
    heartbeat_seconds: float,
) -> AsyncIterator[SourceMessage | IdleHeartbeat]:
    """The items one stream sends: each source's whole state first, then a fresh one after each change of it.

    The stream opens a source before it reads it, so a change after opening is never lost. A wake marks its own
    source for a read, so a source is read only for a wake of its own or a heartbeat. Wakes that pile up while the
    consumer is slow fold into one fresh read per source, so a slow consumer holds no queue and delays no other
    stream. The session is admitted again before every round of reads; the stream ends, sending nothing more,
    when `admit` refuses or `stopped` holds, and `stopped` is read after the admission because a stop during it
    has already set the wake. A read is sent only when it differs from the last one sent of its source, so a wake
    that changes nothing sends nothing. A heartbeat deadline counts from the last item yielded; when it passes,
    each source is asked whether it moved since its last read and is read again only if it did, which recovers a
    lost wake at the price of one cheap check, and the idle heartbeat is yielded unless a read differs. A `last`
    message ends the stream after it, before the sources listed after its source are read.
    """
    changed = asyncio.Event()
    unread = [True] * len(sources)

    opened: list[StreamSource] = []
    loop = asyncio.get_running_loop()
    try:
        for index, source in enumerate(sources):
            await source.open(_wake_of(index, unread, changed))
            opened.append(source)
        sent_digests: list[bytes | None] = [None] * len(sources)
        deadline = loop.time() + heartbeat_seconds
        deadline_passed = False
        while True:
            changed.clear()
            # A stop that lands during the admission has set `changed`, so the check follows the call.
            actor = await admit()
            if actor is None or stopped():
                return
            changed_messages = await _changed_messages(sources, actor, unread, sent_digests, read_all=deadline_passed)
            for message in changed_messages:
                yield message
                if message.last:
                    return
            if changed_messages:
                deadline = loop.time() + heartbeat_seconds
            elif deadline_passed:
                yield IDLE_HEARTBEAT
                deadline = loop.time() + heartbeat_seconds
            deadline_passed = await _wait_for_wake_or_deadline(changed, deadline)
    finally:
        await _closed_all(opened)


class StreamKind(StrEnum):
    TABLE = "table"
    LOBBY = "lobby"


class StreamRefusal(StrEnum):
    """Why a stream ended refused: the one set of `reason`s of its log line."""

    ADMISSION_LOST = "admission_lost"


async def messages_with_end_log(
    items: AsyncIterator[SourceMessage | IdleHeartbeat],
    stopped: Callable[[], bool],
    kind: StreamKind,
    table_id: str | None = None,
) -> AsyncIterator[str]:
    """The text of a stream's items, and one log line when the stream ends: its kind, its table id, how long it lived
    and how it ended, nothing of what it sent. A stream that ends on its own ended its table (a `last` message) or was
    stopped by the server, both ok, or lost its session's admission, which is refused; one that raises failed with
    the exception's type; one closed from outside, which a dropped connection does, is cancelled.
    """
    async with StepTimer("stream.ended", _LOGGER, kind=kind.value, table_id=table_id) as step:
        ended_table = False
        async for item in items:
            if isinstance(item, SourceMessage) and item.last:
                ended_table = True
            yield message_of(item)
        if not (ended_table or stopped()):
            step.refuse(StreamRefusal.ADMISSION_LOST)


class StreamSlots:
    """How many streams each account holds open, whichever kind, against one limit; used on the event loop's thread
    only, so it takes no lock.
    """

    def __init__(self, per_account: int) -> None:
        self._per_account = per_account
        self._held: Counter[str] = Counter()

    def ensure_free(self, account_id: str) -> None:
        """Hold nothing and raise the 429 an account at its limit gets; a probe of a stream asks this and no more."""
        if self._held[account_id] >= self._per_account:
            raise HTTPException(status_code=429, detail="too many open streams")

    def take(self, account_id: str) -> Callable[[], None]:
        """Hold a slot for the account and return the call that gives it back, which does so once however often it is
        called; an account at its limit gets a 429 and holds nothing.
        """
        self.ensure_free(account_id)
        self._held[account_id] += 1
        given_back = False

        def release() -> None:
            nonlocal given_back
            if given_back:
                return
            given_back = True
            self._held[account_id] -= 1
            if not self._held[account_id]:
                del self._held[account_id]

        return release


async def _giving_back_at_the_end(messages: AsyncIterator[str], release: Callable[[], None]) -> AsyncIterator[str]:
    try:
        async for message in messages:
            yield message
    finally:
        release()


def stream_probe_response() -> Response:
    """The answer to a HEAD request of a stream that passed its refusals: the stream's headers, no body, and nothing
    held or registered. The page reads a failed stream's refusal from it.
    """
    return Response(media_type=EVENT_STREAM, headers=STREAM_HEADERS)


def event_stream_response(messages: AsyncIterator[str], release: Callable[[], None]) -> StreamingResponse:
    """The response of a stream that holds a slot: `release` runs when the messages end, fail or are closed, and when
    a response dropped before its first message is collected, which no `finally` of a generator that never started
    reaches.
    """
    held = _giving_back_at_the_end(messages, release)
    weakref.finalize(held, release)
    return StreamingResponse(held, media_type=EVENT_STREAM, headers=STREAM_HEADERS)


def session_admission(request: Request, sessions: SessionRecordStore) -> Callable[[], Awaitable[Actor | None]]:
    """The admission a stream repeats before every read: the actor of the request's session, None once it is refused."""
    # The gate admitted this request by its cookie, so a missing session id is a wiring fault.
    config = installed_web_auth_config(request.app)
    session_id = session_id_from_request(request, config)
    if session_id is None:  # pragma: no cover
        message = "A stream route ran without a session cookie."
        raise RuntimeError(message)

    async def admit() -> Actor | None:
        # Each admission is one call into the store, which takes its own guard; it renews the session.
        admission = await run_in_threadpool(admit_session, session_id, sessions=sessions, config=config)
        if isinstance(admission, ConnectionRefusal):
            return None
        return actor_for(admission)

    return admit


async def _read_version(tables: TableService, table_id: str) -> TableVersion | None:
    versions = await run_in_threadpool(tables.table_versions, (TableId(table_id),))
    return versions[0] if versions else None


async def _read_leased(tables: TableService, table_id: str, agents: frozenset[str]) -> frozenset[str]:
    seats = await run_in_threadpool(tables.leased_seats, (TableId(table_id),), agents)
    return frozenset(seat.account_id for seat in seats)


async def _read_table_view(
    tables: TableService, table_id: str, actor: Actor, attendance: Attendance
) -> TableView | None:
    return await run_in_threadpool(tables.view, actor, table_id, attendance)


def _table_sources(
    tables: TableService,
    presence: Presence,
    reactions: ReactionLog,
    attention_of: Callable[[str, str], StreamSource],
    table_id: str,
    account_id: str,
) -> list[StreamSource]:
    return [
        TableSource(
            presence,
            reactions,
            partial(_read_table_view, tables, table_id),
            partial(_read_version, tables, table_id),
            partial(_read_leased, tables, table_id),
            table_id,
            account_id,
        ),
        attention_of(table_id, account_id),
    ]


async def _table_items(
    first_view: TableView,
    open_sources: Callable[[], list[StreamSource]],
    admit: Callable[[], Awaitable[Actor | None]],
    presence: Presence,
    heartbeat_seconds: float,
) -> AsyncIterator[SourceMessage | IdleHeartbeat]:
    # An ended table has nobody to watch: its one message is its answer, and nothing registers.
    if first_view.ended is not None:
        yield _table_message(first_view, ())
        return
    async for item in stream_messages(
        open_sources(), admit, lambda: presence.stopped, heartbeat_seconds=heartbeat_seconds
    ):
        yield item


def create_streams_router(
    tables: TableService,
    presence: Presence,
    reactions: ReactionLog,
    sessions: SessionRecordStore,
    slots: StreamSlots,
    heartbeat_seconds: float,
    attention_of: Callable[[str, str], StreamSource],
) -> APIRouter:
    """The table stream: the table view, then `attention_of(table_id, account_id)`, the count of the account's other
    tables that wait for it. It holds one of the account's `slots`, which it takes before anything else.
    """
    router = APIRouter()

    @router.api_route(
        TABLES_PATH + "/{table_id}" + TABLE_EVENTS_SUFFIX,
        methods=READ_METHODS,
        response_class=StreamingResponse,
        responses={
            404: {"description": "No table has this id."},
            429: {"description": "The account holds as many streams as it may."},
        },
        openapi_extra=excluded(Exclusion.LIVE_STREAM),
    )
    async def watch_table(table_id: str, request: Request) -> Response:
        opened_as = actor_of(request)
        probing = request.method == "HEAD"
        if probing:
            slots.ensure_free(opened_as.account_id)
        release = (lambda: None) if probing else slots.take(opened_as.account_id)

        read_view = partial(_read_table_view, tables, table_id)

        # Nothing is registered or held open for an id that is no table, and a refusal gives the slot back.
        try:
            first_view = await read_view(opened_as, NOBODY)
            if first_view is None:
                raise HTTPException(status_code=404, detail="table not found")
        except BaseException:
            release()
            raise

        if probing:
            return stream_probe_response()
        admit = session_admission(request, sessions)

        sources = partial(_table_sources, tables, presence, reactions, attention_of, table_id, opened_as.account_id)
        messages = messages_with_end_log(
            _table_items(first_view, sources, admit, presence, heartbeat_seconds),
            lambda: presence.stopped,
            StreamKind.TABLE,
            table_id,
        )
        return event_stream_response(messages, release)

    return router
