from functools import partial
from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, Request, Response

from skat.table.hand_abort import AbortVoteCommand
from skat.web.mcp import AGREE_TO_ABORT_HAND_MARK, REFUSE_TO_ABORT_HAND_MARK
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

# A yes to aborting the running hand: `TABLES_PATH/{table_id}` plus this.
TABLE_ABORT_AGREE_SUFFIX: Final = "/abort/agree"
# A no to aborting the running hand: `TABLES_PATH/{table_id}` plus this.
TABLE_ABORT_REFUSE_SUFFIX: Final = "/abort/refuse"


def create_abort_router(tables: TableService, presence: Presence) -> APIRouter:
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_ABORT_AGREE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=AGREE_TO_ABORT_HAND_MARK,
    )
    async def agree_to_abort_hand(
        table_id: TableIdInPath, body: CommandRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say yes to aborting the running hand while one of its chairs is open. The first yes proposes it; the hand
        ends once more than half of the seated chairs said yes.
        """
        command = AbortVoteCommand(command_id=body.command_id, table_id=table_id)
        return await command_answer(
            partial(tables.agree_to_abort_hand, actor_of(request), command), presence, table_id, response
        )

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_ABORT_REFUSE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=REFUSE_TO_ABORT_HAND_MARK,
    )
    async def refuse_to_abort_hand(
        table_id: TableIdInPath, body: CommandRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say no to the proposal to abort the running hand: the proposal goes."""
        command = AbortVoteCommand(command_id=body.command_id, table_id=table_id)
        return await command_answer(
            partial(tables.refuse_to_abort_hand, actor_of(request), command), presence, table_id, response
        )

    return router
