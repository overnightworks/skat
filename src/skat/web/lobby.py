from abc import ABC, abstractmethod
from datetime import datetime  # noqa: TC003 - pydantic reads the field type at runtime
from typing import TYPE_CHECKING, Final, NamedTuple

from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from skat.table.awaiting import WaitingCase  # noqa: TC001 - pydantic reads the field type at runtime
from skat.table.records import OccupantKind  # noqa: TC001 - pydantic reads the field type at runtime
from skat.web.mcp import Exclusion, excluded
from skat.web.routes import READ_METHODS
from skat.web.streams import (
    SourceMessage,
    StreamEvent,
    StreamKind,
    event_stream_response,
    messages_with_end_log,
    session_admission,
    stream_messages,
    stream_probe_response,
)
from skat.web.table_options import OptionsAnswer, options_answer_of
from skat.web.tables import actor_of
from skat.web.turn_state_answer import TurnStateAnswer, turn_state_answer_of
from skat.web.wakes import AccountTopic, OpenTablesTopic, TableTopic

if TYPE_CHECKING:
    from collections.abc import Callable

    from webauth.ports import SessionRecordStore

    from skat.table.lobby import LobbyEntryView, OpenEntryView
    from skat.table.records import Actor
    from skat.table.rules import Attendance
    from skat.table.service import TableService
    from skat.table.transactions import OccupiedChair, TableVersion
    from skat.web.presence import Presence
    from skat.web.presence_roster import Present
    from skat.web.streams import StreamSlots
    from skat.web.wakes import Registration, Topic, WakeList

LOBBY_EVENTS_PATH: Final = "/api/lobby/events"


class LobbyChairAnswer(BaseModel):
    seat: int
    occupant_name: str | None
    occupant_kind: OccupantKind | None
    is_mine: bool
    ready: bool
    total: int | None
    is_away: bool
    is_turn: bool
    hold_seconds_left: int | None
    turn_state: TurnStateAnswer | None = None


class LobbyTableAnswer(BaseModel):
    id: str
    private: bool
    title_name: str | None
    game_number: int | None
    game_count: int | None
    dealt: bool
    awaits_you: bool
    waits_on: WaitingCase | None
    result_waits: bool
    series_over: bool
    ends_at: datetime | None
    chairs: list[LobbyChairAnswer]


class MineAnswer(BaseModel):
    tables: list[LobbyTableAnswer]


class OpenChairAnswer(BaseModel):
    seat: int
    occupant_name: str | None
    occupant_kind: OccupantKind | None
    is_away: bool
    hold_seconds_left: int | None
    turn_state: TurnStateAnswer | None = None


class OpenTableAnswer(BaseModel):
    id: str
    title_name: str | None
    game_number: int | None
    game_count: int | None
    options: OptionsAnswer
    watchers: int
    free_chairs: int
    dealt: bool
    waiting_seat: int | None
    ends_at: datetime | None
    chairs: list[OpenChairAnswer]


class OpenAnswer(BaseModel):
    tables: list[OpenTableAnswer]


def _table_answer_of(entry: LobbyEntryView) -> LobbyTableAnswer:
    return LobbyTableAnswer(
        id=entry.id,
        private=entry.private,
        title_name=entry.title_name,
        game_number=entry.game_number,
        game_count=entry.game_count,
        dealt=entry.dealt,
        awaits_you=entry.awaits_you,
        waits_on=entry.waits_on,
        result_waits=entry.result_waits,
        series_over=entry.series_over,
        ends_at=entry.ends_at,
        chairs=[
            LobbyChairAnswer(
                seat=chair.seat,
                occupant_name=chair.occupant_name,
                occupant_kind=chair.occupant_kind,
                is_mine=chair.is_mine,
                ready=chair.ready,
                total=chair.total,
                is_away=chair.is_away,
                is_turn=chair.is_turn,
                hold_seconds_left=chair.hold_seconds_left,
                turn_state=turn_state_answer_of(chair.turn_state),
            )
            for chair in entry.chairs
        ],
    )


def _open_answer_of(entry: OpenEntryView) -> OpenTableAnswer:
    return OpenTableAnswer(
        id=entry.id,
        title_name=entry.title_name,
        game_number=entry.game_number,
        game_count=entry.game_count,
        options=options_answer_of(entry.options),
        watchers=entry.watchers,
        free_chairs=entry.free_chairs,
        dealt=entry.dealt,
        waiting_seat=entry.waiting_seat,
        ends_at=entry.ends_at,
        chairs=[
            OpenChairAnswer(
                seat=chair.seat,
                occupant_name=chair.occupant_name,
                occupant_kind=chair.occupant_kind,
                is_away=chair.is_away,
                hold_seconds_left=chair.hold_seconds_left,
                turn_state=turn_state_answer_of(chair.turn_state),
            )
            for chair in entry.chairs
        ],
    )


class _TableStanding(NamedTuple):
    """What a read stands on at one table: its version, the times of its turn statements, who is connected there
    and which of its sitters are agents whose lease runs, who count as present without a stream.
    """

    table_id: str
    version: int
    turn_statement_times: tuple[datetime, ...]
    connected: frozenset[str]
    leased: frozenset[str]


def _standing_at(
    listed: tuple[TableVersion, ...], present: Present, seats: frozenset[OccupiedChair]
) -> tuple[_TableStanding, ...]:
    return tuple(
        _TableStanding(
            table.table_id.value,
            table.version,
            table.turn_statement_times,
            present.at(table.table_id.value).streams,
            frozenset(seat.account_id for seat in seats if seat.table_id == table.table_id),
        )
        for table in listed
    )


class _TopicHoldingSource(ABC):
    """A source of tables woken by one account's topic and the topics of the tables it lists.

    Every read swaps the registration for one that holds the topics it names, on the event loop's thread and with no
    await between registering the new and dropping the old, so no topic is ever unheld. The tables' records are read
    after the swap, so a commit before it is in the read and a commit after it wakes the stream. The `standing`
    topics are held from `open` on, before the first read.

    A read stands on the list it was made from and, at each table, its version, its turn statement times, who is
    connected and which sitters have a running lease. A heartbeat asks again for the list with the versions and the
    statements, one or two cheap reads of the index, and for the leased sitters, a read of the chairs only while some
    lease runs; the source has moved only when that or who is connected differs from what the last read stood on. A
    lease of an account that sits at none of the tables moves nothing.
    """

    def __init__(
        self,
        tables: TableService,
        presence: Presence,
        wakes: WakeList,
        account_id: str,
        standing: tuple[Topic, ...] = (),
    ) -> None:
        self._tables = tables
        self._presence = presence
        self._wakes = wakes
        self._account_id = account_id
        self._standing = standing
        self._wake: Callable[[], None] | None = None
        self._registration: Registration | None = None
        self._read_stood_on: tuple[_TableStanding, ...] | None = None

    async def open(self, wake: Callable[[], None]) -> None:  # NOSONAR(S7503) StreamSource.open is async
        self._wake = wake
        self._registration = self._wakes.register([AccountTopic(self._account_id), *self._standing], wake)

    async def moved(self, actor: Actor, /) -> bool:
        listed = await self._listed(actor)
        present = await self._presence.roster()
        seats = await self._leased_seats(listed, present.agents)
        return _standing_at(listed, present, seats) != self._read_stood_on

    async def close(self) -> None:  # NOSONAR(S7503) StreamSource.close is async
        assert self._registration is not None  # noqa: S101 - narrows the type; the loop closes only an opened source
        self._wakes.unregister(self._registration)

    @abstractmethod
    async def _listed(self, actor: Actor) -> tuple[TableVersion, ...]: ...  # pragma: no cover - abstract

    async def _leased_seats(self, listed: tuple[TableVersion, ...], agents: frozenset[str]) -> frozenset[OccupiedChair]:
        return await run_in_threadpool(self._tables.leased_seats, [table.table_id for table in listed], agents)

    async def _stand_on(self, listed: tuple[TableVersion, ...]) -> dict[str, Attendance]:
        """Hold the topics of the listed tables, remember what this read stands on and return who is present at each
        of them.
        """
        present = await self._presence.roster()
        seats = await self._leased_seats(listed, present.agents)
        assert self._wake is not None  # noqa: S101 - narrows the type; the loop reads only an opened source
        assert self._registration is not None  # noqa: S101 - narrows the type; the loop reads only an opened source
        topics = [TableTopic(table.table_id.value) for table in listed]
        previous, self._registration = (
            self._registration,
            self._wakes.register([AccountTopic(self._account_id), *self._standing, *topics], self._wake),
        )
        self._wakes.unregister(previous)
        self._read_stood_on = _standing_at(listed, present, seats)
        return {table.table_id.value: present.at(table.table_id.value) for table in listed}


class AccountTablesSource(_TopicHoldingSource, ABC):
    """The tables one account holds a chair at as a stream source, woken by its account and by those tables.

    It is no presence: nothing here connects the account to a table. A table named as `apart_from` is neither read
    nor held, so a change there never wakes the source. A table that ended, or a chair the account left, drops out of
    the next swap.
    """

    def __init__(
        self,
        tables: TableService,
        presence: Presence,
        wakes: WakeList,
        account_id: str,
        days: int,
        apart_from: str | None = None,
    ) -> None:
        super().__init__(tables, presence, wakes, account_id)
        self._days = days
        self._apart_from = apart_from

    async def read(self, actor: Actor) -> SourceMessage:
        listed = await self._listed(actor)
        connected = await self._stand_on(listed)
        held = tuple(table.table_id for table in listed)
        entries = await run_in_threadpool(self._tables.my_tables, actor.account_id, held, connected, self._days)
        return self._message_of(entries)

    async def _listed(self, actor: Actor) -> tuple[TableVersion, ...]:
        held = await run_in_threadpool(self._tables.held_tables, actor.account_id)
        return tuple(table for table in held if table.table_id.value != self._apart_from)

    @abstractmethod
    def _message_of(self, entries: tuple[LobbyEntryView, ...]) -> SourceMessage: ...  # pragma: no cover - abstract


class OpenTablesSource(_TopicHoldingSource):
    """The open tables the account holds no chair at, whole, as the event `open`.

    It holds the topic of the open tables, which a table opened wakes, and the topics of the tables it lists, so a
    sit, a stand-up, an absence, a watcher and an end at one of them reach it. Taking a chair wakes the account's topic,
    which moves the table to the account's own list.
    """

    def __init__(self, tables: TableService, presence: Presence, wakes: WakeList, account_id: str, days: int) -> None:
        super().__init__(tables, presence, wakes, account_id, (OpenTablesTopic(),))
        self._days = days

    async def read(self, actor: Actor) -> SourceMessage:
        listed = await self._listed(actor)
        connected = await self._stand_on(listed)
        ids = tuple(table.table_id for table in listed)
        entries = await run_in_threadpool(self._tables.open_tables, actor.account_id, ids, connected, self._days)
        answer = OpenAnswer(tables=[_open_answer_of(entry) for entry in entries])
        return SourceMessage(answer.model_dump_json(), event=StreamEvent.OPEN)

    async def _listed(self, actor: Actor) -> tuple[TableVersion, ...]:  # noqa: ARG002 - the open list is the same for every account
        ids = await run_in_threadpool(self._tables.open_table_ids)
        return await run_in_threadpool(self._tables.table_versions, ids)


class LobbySource(AccountTablesSource):
    """The account's tables, whole, as the event `mine`."""

    def _message_of(self, entries: tuple[LobbyEntryView, ...]) -> SourceMessage:
        answer = MineAnswer(tables=[_table_answer_of(entry) for entry in entries])
        return SourceMessage(answer.model_dump_json(), event=StreamEvent.MINE)


class AttentionSource(AccountTablesSource):
    """How many of the account's tables apart from one wait for it, as the event `attention`: one whole number."""

    def _message_of(self, entries: tuple[LobbyEntryView, ...]) -> SourceMessage:
        return SourceMessage(str(sum(entry.awaits_you for entry in entries)), event=StreamEvent.ATTENTION)


def create_lobby_router(
    tables: TableService,
    presence: Presence,
    wakes: WakeList,
    sessions: SessionRecordStore,
    slots: StreamSlots,
    heartbeat_seconds: float,
    paused_table_days: int,
) -> APIRouter:
    router = APIRouter()

    @router.api_route(
        LOBBY_EVENTS_PATH,
        methods=READ_METHODS,
        response_class=StreamingResponse,
        responses={429: {"description": "The account holds as many streams as it may."}},
        openapi_extra=excluded(Exclusion.LIVE_STREAM),
    )
    async def watch_lobby(request: Request) -> Response:
        account_id = actor_of(request).account_id
        if request.method == "HEAD":
            slots.ensure_free(account_id)
            return stream_probe_response()
        sources = [
            LobbySource(tables, presence, wakes, account_id, paused_table_days),
            OpenTablesSource(tables, presence, wakes, account_id, paused_table_days),
        ]
        admit = session_admission(request, sessions)

        messages = messages_with_end_log(
            stream_messages(sources, admit, lambda: presence.stopped, heartbeat_seconds=heartbeat_seconds),
            lambda: presence.stopped,
            StreamKind.LOBBY,
        )
        return event_stream_response(messages, slots.take(account_id))

    return router
