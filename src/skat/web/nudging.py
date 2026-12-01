"""A seated player's nudge of the seat the table waits for.

The nudge is stored on the nudged chair, decided by `TableService.nudge` under the table's row lock, and moves no table
version; the table's streams are woken so that every page reads the chair's new state, and an agent in the nudged seat
is told on its view's URI at once. Every pod reads the same nudges from the store; the rules are
`skat.table.nudging`.
"""

from typing import TYPE_CHECKING, Annotated, Final

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from skat.table.nudging import NUDGES_PER_VERSION, NudgeRefusal, NudgeRequest
from skat.table.rules import CHAIRS_PER_TABLE
from skat.web.mcp import NUDGE_SEAT_MARK
from skat.web.tables import TABLES_PATH, RefusalAnswer, TableAnswer, actor_of, answer_of

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from skat.table.service import TableService
    from skat.web.presence import Presence

# A nudge of a seat the table waits for: `TABLES_PATH/{table_id}` plus this.
TABLE_NUDGE_SUFFIX: Final = "/nudge"

NUDGE_RESPONSES: Final[dict[int | str, dict[str, object]]] = {
    404: {"description": "No table has this id."},
    409: {"model": RefusalAnswer, "description": "The nudge changed nothing; the reason says why."},
}


class NudgeBody(BaseModel):
    """What a nudger read: the table's version, the seat it nudges and how many nudges that seat had then."""

    model_config = ConfigDict(extra="forbid")

    version: Annotated[int, Field(strict=True)]
    seat: Annotated[int, Field(strict=True, ge=1, le=CHAIRS_PER_TABLE)]
    nudges: Annotated[int, Field(strict=True, ge=0, le=NUDGES_PER_VERSION)]


def create_nudging_router(
    tables: TableService, presence: Presence, tell_agent: Callable[[str, str], Awaitable[None]]
) -> APIRouter:
    """The nudge route; `tell_agent(table_id, account_id)` tells an agent its view changed, on the event loop."""
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_NUDGE_SUFFIX,
        response_model=TableAnswer,
        responses=NUDGE_RESPONSES,
        openapi_extra=NUDGE_SEAT_MARK,
    )
    async def nudge_seat(
        table_id: str, body: NudgeBody, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Nudge a seat the table is waiting for, to ask it to act; it changes nothing at the table. Send the table's
        `version`, the chair's `seat` and its `nudges`, the count read_table shows. A nudge works a minute after the
        table began to wait at that version, at most twice per chair.
        """
        response.headers["Cache-Control"] = "no-store"
        asked = NudgeRequest(version=body.version, seat=body.seat, nudges=body.nudges)
        result = await run_in_threadpool(
            tables.nudge, actor_of(request), table_id, asked, await presence.attendance(table_id)
        )
        if result is None:
            raise HTTPException(status_code=404, detail="table not found")
        if result.refusal is not None:
            return _refused(result.refusal)
        if result.made:
            presence.wake_table(table_id)
            agent = await run_in_threadpool(tables.agent_in_chair, table_id, body.seat)
            if agent is not None:
                await tell_agent(table_id, agent)
        return answer_of(result.view)

    return router


def _refused(refusal: NudgeRefusal) -> JSONResponse:
    answer = RefusalAnswer(reason=refusal, holder_name=None)
    return JSONResponse(answer.model_dump(mode="json"), status_code=409, headers={"Cache-Control": "no-store"})
