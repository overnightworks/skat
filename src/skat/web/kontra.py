from functools import partial
from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, Request, Response

from skat.engine.kontra import Word  # noqa: TC001 - pydantic reads the field type at runtime
from skat.table.kontra import KontraCommand
from skat.web.mcp import SAY_KONTRA_MARK, SAY_NO_WORD_MARK
from skat.web.tables import (
    COMMAND_RESPONSES,
    TABLES_PATH,
    CommandRequest,
    TableAnswer,
    TableIdInPath,
    TableVersion,
    actor_of,
    command_answer,
)

if TYPE_CHECKING:
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A word said on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_KONTRA_SUFFIX: Final = "/kontra"
# The answer that a seat says no word now: `TABLES_PATH/{table_id}` plus this.
TABLE_NO_WORD_SUFFIX: Final = TABLE_KONTRA_SUFFIX + "/no-word"


class KontraRequest(CommandRequest):
    """A client names the word and the version it saw: its seat and position come from the session."""

    version: TableVersion
    word: Word


class NoWordRequest(CommandRequest):
    """A client names the version it saw: its seat and position come from the session."""

    version: TableVersion


def create_kontra_router(tables: TableService, presence: Presence) -> APIRouter:
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_KONTRA_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=SAY_KONTRA_MARK,
    )
    async def say_kontra(
        table_id: TableIdInPath, body: KontraRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say Kontra, Re, Supra or Hirsch at a table that plays Kontra; each word doubles the list score once more.
        Send the `word` your ask names.
        """
        command = KontraCommand(command_id=body.command_id, table_id=table_id, version=body.version, word=body.word)
        return await command_answer(
            partial(tables.say_kontra, actor_of(request), command), presence, table_id, response
        )

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_NO_WORD_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=SAY_NO_WORD_MARK,
    )
    async def say_no_word(
        table_id: TableIdInPath, body: NoWordRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Answer the word your ask names with no word now, so that the table stops asking for it. The word stays open
        until you play your next card, unless the table's Kontra deadline is the first card: then it is given up.
        """
        command = KontraCommand(command_id=body.command_id, table_id=table_id, version=body.version, word=None)
        return await command_answer(
            partial(tables.say_kontra, actor_of(request), command), presence, table_id, response
        )

    return router
