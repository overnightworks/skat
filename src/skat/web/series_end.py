from functools import partial
from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, Request, Response

from skat.table.series_end import END_ANSWER_SECONDS, SeriesEndCommand
from skat.web.mcp import AGREE_TO_END_SERIES_MARK, REFUSE_TO_END_SERIES_MARK
from skat.web.tables import (
    COMMAND_RESPONSES,
    TABLES_PATH,
    CommandRequest,
    TableAnswer,
    TableIdInPath,
    actor_of,
    command_answer,
)

if TYPE_CHECKING:
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A yes to ending the series early: `TABLES_PATH/{table_id}` plus this.
TABLE_SERIES_END_AGREE_SUFFIX: Final = "/series-end/agree"
# A no to ending the series early: `TABLES_PATH/{table_id}` plus this.
TABLE_SERIES_END_REFUSE_SUFFIX: Final = "/series-end/refuse"


def create_series_end_router(tables: TableService, presence: Presence) -> APIRouter:
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_SERIES_END_AGREE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=AGREE_TO_END_SERIES_MARK,
    )
    async def agree_to_end_series(
        table_id: TableIdInPath, body: CommandRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say yes to ending a table's series early, between games. With no proposal standing this proposes the end; the
        series ends only when every seat said yes, and a seat that says no or stays silent for a minute counts as no.
        """
        command = SeriesEndCommand(command_id=body.command_id, table_id=table_id)
        answer = await command_answer(
            partial(tables.agree_to_end_series, actor_of(request), command), presence, table_id, response
        )
        # Another timer for the same proposal finds its minute not over yet, or the proposal gone.
        if isinstance(answer, TableAnswer) and answer.series is not None and answer.series.end_proposal is not None:
            presence.end_answer_watch.watch(table_id, END_ANSWER_SECONDS)
        return answer

    _add_refuse_to_end_series(router, tables, presence)
    return router


def _add_refuse_to_end_series(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_SERIES_END_REFUSE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=REFUSE_TO_END_SERIES_MARK,
    )
    async def refuse_to_end_series(
        table_id: TableIdInPath, body: CommandRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say no to the proposal to end the series early: the proposal ends and the series plays on."""
        command = SeriesEndCommand(command_id=body.command_id, table_id=table_id)
        answer = await command_answer(
            partial(tables.refuse_to_end_series, actor_of(request), command), presence, table_id, response
        )
        # The proposal held the next deal back; a replay asks again, so a deal lost after the first commit follows.
        if isinstance(answer, TableAnswer):
            await presence.deal_after_hand(
                table_id, passed_in=answer.passed_in is not None, result=answer.result is not None
            )
        return answer
