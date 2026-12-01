from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, Request, Response

from skat.table.records import StopPlaying
from skat.web.mcp import STOP_PLAYING_MARK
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

# „Aufhören“ at a series' end: `TABLES_PATH/{table_id}` plus this.
TABLE_STOP_PLAYING_SUFFIX: Final = "/stop-playing"


def create_stopping_router(tables: TableService, presence: Presence) -> APIRouter:
    """The route on which a seated person ends the table at the series' end."""
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_STOP_PLAYING_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=STOP_PLAYING_MARK,
    )
    async def stop_playing(
        table_id: TableIdInPath, body: CommandRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say „Aufhören“ after a table's series has ended: the table ends for everyone and every page returns to the
        lobby. It is the answer to „Neue Serie“ for a seat that does not want to play on.
        """
        command = StopPlaying(command_id=body.command_id, table_id=table_id)
        answer = await command_answer(
            lambda _connected: tables.stop_playing(actor_of(request), command), presence, table_id, response
        )
        if isinstance(answer, TableAnswer) and answer.ended is not None:
            presence.table_ended(table_id)
        return answer

    return router
