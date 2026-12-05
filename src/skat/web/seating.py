from functools import partial
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from skat.table.records import CreateTable, OccupantKind, SitDown, StandUp, Visibility
from skat.table.rules import CHAIRS_PER_TABLE, STAND_UP
from skat.table.series_end import END_ANSWER_SECONDS
from skat.table.service import CommandIdReusedError
from skat.web.command_routes import command_route
from skat.web.mcp import OPEN_TABLE_MARK, SIT_DOWN_MARK, STAND_UP_MARK
from skat.web.table_options import OptionsRequest, SeriesLengthRequest, table_options_of
from skat.web.tables import (
    COMMAND_RESPONSES,
    TABLE_SIT_SUFFIX,
    TABLE_STAND_SUFFIX,
    TABLES_PATH,
    CommandRequest,
    TableAnswer,
    TableIdInPath,
    actor_of,
    answer_of,
    command_answer,
)
from skat.web.wakes import AccountTopic, OpenTablesTopic

if TYPE_CHECKING:
    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence
    from skat.web.wakes import WakeList


class CreateTableRequest(CommandRequest):
    """The opener names the series length and may set the rule options; without them the table plays the official
    rules. The table is listed to every member of the app unless `visibility` is private, which lists it to its chair
    holders only.
    """

    series_length: SeriesLengthRequest
    options: OptionsRequest | None = None
    visibility: Annotated[
        Visibility,
        Field(
            description=(
                "Who the lobby lists the table to, fixed at opening: `open` to every member, `private` only to its "
                "chair holders. Both stay reachable by link."
            )
        ),
    ] = Visibility.OPEN


class SitDownRequest(CommandRequest):
    seat: Annotated[int, Field(strict=True, ge=1, le=CHAIRS_PER_TABLE)]


async def _free_chair(presence: Presence, answer: TableAnswer) -> None:  # NOSONAR(S7503) AfterAnswer is awaited
    presence.chair_freed(answer.id)


@command_route(TABLE_STAND_SUFFIX, STAND_UP, STAND_UP_MARK, then=_free_chair)
def stand_up(table_id: TableIdInPath, body: CommandRequest) -> StandUp:
    """Leave your own chair at a Skat table; it keeps its number and becomes free. While a hand runs, the hand waits
    for a sitter, and until it ends you may sit again only in the chair you left.
    """
    return StandUp(command_id=body.command_id, table_id=table_id)


def _create_chairs_router(
    tables: TableService, presence: Presence, reactions: ReactionLog, wakes: WakeList, choice_url: str
) -> APIRouter:
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_SIT_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=SIT_DOWN_MARK,
    )
    async def sit_down(
        table_id: TableIdInPath, body: SitDownRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Take a free chair at a Skat table, `seat` being its number, 1 to 3. The sit that fills the third chair deals
        the first hand; where a hand waits for a sitter, the sit takes that seat over as it stands.
        """
        command = SitDown(command_id=body.command_id, table_id=table_id, seat=body.seat)
        actor = actor_of(request)
        # The link is the person's own: an agent refused a seat cannot say yes for anyone.
        link = choice_url if actor.kind is OccupantKind.PERSON else None
        answer = await command_answer(
            partial(tables.sit, actor, command), presence, reactions, table_id, response, choice_url=link
        )
        # A sit while a result is pending marks the sitter ready, which may complete the marks.
        if isinstance(answer, TableAnswer):
            presence.chair_taken(table_id)
            wakes.wake(AccountTopic(actor_of(request).account_id))
            if answer.result is not None:
                await presence.deal_now(table_id)
            # A sit into a waiting series end starts the one minute afresh; an earlier timer finds it not over yet.
            if answer.series is not None and answer.series.new_series_answer_by:
                presence.end_answer_watch.watch(table_id, END_ANSWER_SECONDS)
        return answer

    stand_up.add_to(router, tables, presence, reactions)
    return router


def create_seating_router(
    tables: TableService, presence: Presence, reactions: ReactionLog, wakes: WakeList, choice_url: str
) -> APIRouter:
    """The routes that open a table and take or leave its chairs; `choice_url` is where a person refused a chair for
    not having said yes to agents is told to say it.
    """
    router = APIRouter()

    @router.post(
        TABLES_PATH,
        responses={409: {"description": "The command id came back with another request."}},
        openapi_extra=OPEN_TABLE_MARK,
    )
    async def create_table(body: CreateTableRequest, request: Request, response: Response) -> TableAnswer:
        """Open a new Skat table with you in chair 1: `series_length` games, `options` the rule options (the official
        rules when left out) and `visibility` open or private. The answer is the table as read_table gives it; its link
        is /t/ and the table's id.
        """
        # The answer names people, so no cache may keep it past the gate.
        response.headers["Cache-Control"] = "no-store"
        try:
            options = table_options_of(body.options)
            command = CreateTable(
                command_id=body.command_id,
                series_length=body.series_length,
                options=options,
                visibility=body.visibility,
            )
            created = await run_in_threadpool(tables.create, actor_of(request), command)
        except CommandIdReusedError:
            raise HTTPException(status_code=409, detail="command id reused with another request") from None
        # Presence belongs to the event loop's thread, so the wait and the note start here and not on the worker.
        if created.ended is None:
            presence.chair_taken(created.id)
            wakes.wake(AccountTopic(actor_of(request).account_id))
            if command.visibility is Visibility.OPEN:
                wakes.wake(OpenTablesTopic())
        # A retry finds a table that has moved on; the answer is read as read_table reads it, with who is present.
        view = await run_in_threadpool(
            tables.view, actor_of(request), created.id, await presence.attendance(created.id)
        )
        assert view is not None  # noqa: S101 - narrows the type; a created or replayed table is never deleted
        return answer_of(view)

    router.include_router(_create_chairs_router(tables, presence, reactions, wakes, choice_url))
    return router
