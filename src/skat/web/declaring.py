from collections.abc import Awaitable, Callable
from functools import partial
from typing import TYPE_CHECKING, Annotated, Final

from fastapi import APIRouter, Request, Response
from pydantic import Field

from skat.engine.declaration import SKAT_SIZE, Declare, PutBack, TakeSkat
from skat.table.declaring import DeclaringCommand
from skat.web.declaration_tokens import GAME_TOKENS, AnnouncementToken, GameToken
from skat.web.mcp import DECLARE_GAME_MARK, PUT_BACK_CARDS_MARK, TAKE_SKAT_MARK
from skat.web.tables import (
    ANNOUNCEMENTS_OF_TOKEN,
    COMMAND_RESPONSES,
    TABLES_PATH,
    CardChoice,
    CommandRequest,
    TableAnswer,
    TableIdInPath,
    TableVersion,
    actor_of,
    card_of,
    command_answer,
)

if TYPE_CHECKING:
    from skat.engine.declaration import DeclaringStep
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A take, put-back or declaration on a table: `TABLES_PATH/{table_id}` plus the step's suffix.
TABLE_DECLARING_TAKE_SUFFIX: Final = "/declaring/take"
TABLE_DECLARING_PUT_BACK_SUFFIX: Final = "/declaring/put-back"
TABLE_DECLARING_DECLARE_SUFFIX: Final = "/declaring/declare"

_GAME_KINDS: Final = {token: kind for kind, token in GAME_TOKENS.items()}


class _DeclaringRequest(CommandRequest):
    """A client names only the version it saw: its seat and position come from the session."""

    version: TableVersion


class PutBackRequest(_DeclaringRequest):
    cards: Annotated[list[CardChoice], Field(min_length=SKAT_SIZE, max_length=SKAT_SIZE)]


class DeclareRequest(_DeclaringRequest):
    """`hand=true` is how a Hand game is said: the take the page held back is no server step."""

    game: GameToken
    hand: Annotated[bool, Field(strict=True)]
    ouvert: Annotated[bool, Field(strict=True)]
    announcement: AnnouncementToken


type StepTaker = Callable[[str, _DeclaringRequest, Request, Response, DeclaringStep], Awaitable[Response | TableAnswer]]


def _step_taker(tables: TableService, presence: Presence) -> StepTaker:
    async def take_step(
        table_id: TableIdInPath, body: _DeclaringRequest, request: Request, response: Response, step: DeclaringStep
    ) -> Response | TableAnswer:
        command = DeclaringCommand(command_id=body.command_id, table_id=table_id, version=body.version, step=step)
        return await command_answer(
            partial(tables.take_declaring_step, actor_of(request), command), presence, table_id, response
        )

    return take_step


def _add_take(router: APIRouter, take_step: StepTaker) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_DECLARING_TAKE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=TAKE_SKAT_MARK,
    )
    async def take(
        table_id: TableIdInPath, body: _DeclaringRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Take the two skat cards into the declarer's hand, which then holds twelve cards."""
        return await take_step(table_id, body, request, response, TakeSkat())


def _add_put_back(router: APIRouter, take_step: StepTaker) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_DECLARING_PUT_BACK_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=PUT_BACK_CARDS_MARK,
    )
    async def put_back(
        table_id: TableIdInPath, body: PutBackRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Put two cards back as the skat, any two of the declarer's twelve, sent as `cards`."""
        return await take_step(table_id, body, request, response, PutBack(tuple(card_of(card) for card in body.cards)))


def _add_declare(router: APIRouter, take_step: StepTaker) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_DECLARING_DECLARE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=DECLARE_GAME_MARK,
    )
    async def declare(
        table_id: TableIdInPath, body: DeclareRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Declare the game the declarer plays, and with it start the play of the hand. `hand` true plays without the
        skat and holds only before `take_skat`; `announcement` and `ouvert` only where the game allows them.
        """
        step = Declare(
            _GAME_KINDS[body.game],
            hand=body.hand,
            ouvert=body.ouvert,
            announcement=ANNOUNCEMENTS_OF_TOKEN[body.announcement],
        )
        return await take_step(table_id, body, request, response, step)


def create_declaring_router(tables: TableService, presence: Presence) -> APIRouter:
    router = APIRouter()
    take_step = _step_taker(tables, presence)
    _add_take(router, take_step)
    _add_put_back(router, take_step)
    _add_declare(router, take_step)
    return router
