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
        """Say Kontra, Re, Supra or Hirsch at a Skat table that plays Kontra; each word doubles the game's list score
        once more.

        An opponent says Kontra, the declarer answers with Re, the opponent who said Kontra with Supra and the declarer
        with Hirsch, as far as the table's `options.kontra.reach` allows. Send the word your table's view asks for as
        `word`, or `hand.playing.kontra.my_word` names in the answer of read_table; a word stays open until the caller
        plays his next card, and play never waits for it, unless the table's `options.kontra.deadline` is `first-card`:
        then the words end with the hand's first card, which waits until each opponent who may say Kontra has said it or
        answered no word, and the declarer has answered a Kontra; `hand.playing.kontra.first_card_waits_on` names the
        seats it waits on and is empty when it waits for none. Refused: a stale version, not the caller's word, too
        late, beyond the table's reach, an opponent who did not bid where the table asks it, a table without Kontra, an
        opponent's give-up waiting for the declarer.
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
        """Say that the caller's seat says no word now: it answers the word `hand.playing.kontra.my_word` names, so
        that the table stops asking for it, and `hand.playing.kontra.my_word_answered` of the answer of this call or of
        read_table shows it.

        The word stays open: the caller may still say it until he plays his next card, and play never waits for it. At a
        table whose `options.kontra.deadline` is `first-card` the answer gives the word up for good and ends the wait of
        the hand's first card for the caller's seat. Answering a second time changes nothing. Refused: a stale version,
        not the caller's word, too late, beyond the table's reach, an opponent who did not bid where the table asks it,
        a table without Kontra, an opponent's give-up waiting for the declarer.
        """
        command = KontraCommand(command_id=body.command_id, table_id=table_id, version=body.version, word=None)
        return await command_answer(
            partial(tables.say_kontra, actor_of(request), command), presence, table_id, response
        )

    return router
