from functools import partial
from typing import TYPE_CHECKING, Final

from fastapi import APIRouter, Request, Response

from skat.table.playing import (
    AgreeToGiveUpCommand,
    DeclineGiveUpCommand,
    GiveUpCommand,
    PlayCardCommand,
    PlayOpenCommand,
    ShortenCommand,
    ThrowDownCommand,
)
from skat.web.declaration_tokens import AnnouncementToken
from skat.web.mcp import (
    AGREE_TO_GIVE_UP_MARK,
    DECLINE_GIVE_UP_MARK,
    GIVE_UP_GAME_MARK,
    PLAY_CARD_MARK,
    PLAY_OPEN_MARK,
    SHORTEN_GAME_MARK,
    THROW_DOWN_CARDS_MARK,
)
from skat.web.tables import (
    ANNOUNCEMENTS_OF_TOKEN,
    COMMAND_RESPONSES,
    TABLES_PATH,
    CardChoice,
    CommandId,
    CommandRequest,
    TableAnswer,
    TableIdInPath,
    TableVersion,
    actor_of,
    card_of,
    command_answer,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from skat.table.records import Actor
    from skat.table.rules import Attendance
    from skat.table.service import TableService
    from skat.table.views import CommandResult
    from skat.web.presence import Presence

# A card played on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_CARD_SUFFIX: Final = "/card"
# The declarer's give-up on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_GIVE_UP_SUFFIX: Final = "/give-up"
# The declarer's shortening on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_SHORTEN_SUFFIX: Final = "/shorten"
# An opponent's open play on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_PLAY_OPEN_SUFFIX: Final = "/play-open"
# An opponent's yes to the declarer's give-up: `TABLES_PATH/{table_id}` plus this.
TABLE_GIVE_UP_AGREE_SUFFIX: Final = "/give-up/agree"
# An opponent's no to the declarer's give-up: `TABLES_PATH/{table_id}` plus this.
TABLE_GIVE_UP_DECLINE_SUFFIX: Final = "/give-up/decline"
# A side's throw-down on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_THROW_DOWN_SUFFIX: Final = "/throw-down"


class PlayCardRequest(CardChoice):
    """A client names only the card and the version it saw: its seat and position come from the session."""

    command_id: CommandId
    version: TableVersion


class GiveUpRequest(CommandRequest):
    """A client names only the version it saw: it cannot send consent, and its seat comes from the session."""

    version: TableVersion


class ShortenRequest(CommandRequest):
    """A client names the version it saw and the level it demands, none by default: its seat comes from the session."""

    version: TableVersion
    claim: AnnouncementToken = AnnouncementToken.NONE


class PlayOpenRequest(CommandRequest):
    """A client names only the version it saw: its seat comes from the session, so it cannot play open for another."""

    version: TableVersion


class AgreeToGiveUpRequest(CommandRequest):
    """A client names only the version it saw: its seat comes from the session, so it cannot answer for another."""

    version: TableVersion


class DeclineGiveUpRequest(CommandRequest):
    """A client names only the version it saw: its seat comes from the session, so it cannot answer for another."""

    version: TableVersion


class ThrowDownRequest(CommandRequest):
    """A client names only the version it saw: its seat, and so its side, come from the session."""

    version: TableVersion


def create_playing_router(tables: TableService, presence: Presence) -> APIRouter:
    router = APIRouter()
    _add_play_card(router, tables, presence)
    _add_give_up(router, tables, presence)
    _add_shorten(router, tables, presence)
    _add_play_open(router, tables, presence)
    _add_agree_to_give_up(router, tables, presence)
    _add_decline_give_up(router, tables, presence)
    _add_throw_down(router, tables, presence)
    return router


def _add_play_card(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_CARD_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=PLAY_CARD_MARK,
    )
    async def play_card(
        table_id: TableIdInPath, body: PlayCardRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Play one card from your hand on your turn; take it from the ask's `legal_cards`."""
        command = PlayCardCommand(
            command_id=body.command_id, table_id=table_id, version=body.version, card=card_of(body)
        )
        return await command_answer(
            partial(tables.play_card, actor_of(request), command),
            presence,
            table_id,
            response,
        )


def _add_give_up(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_GIVE_UP_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=GIVE_UP_GAME_MARK,
    )
    async def give_up_game(
        table_id: TableIdInPath, body: GiveUpRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Give up the game for your side, as the declarer or an opponent; this cannot be undone. The table's give-up
        options decide whether it ends at once or another seat is asked first.
        """
        command = GiveUpCommand(command_id=body.command_id, table_id=table_id, version=body.version)
        return await command_answer(
            partial(tables.give_up, actor_of(request), command),
            presence,
            table_id,
            response,
        )


def _add_shorten(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_SHORTEN_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=SHORTEN_GAME_MARK,
    )
    async def shorten_game(
        table_id: TableIdInPath, body: ShortenRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Shorten the game as the declarer: ask both opponents to end it now, optionally demanding a level as `claim`.
        They answer with agree_to_give_up and decline_give_up; one no plays the game on with your remaining cards open.
        """
        command = ShortenCommand(
            command_id=body.command_id,
            table_id=table_id,
            version=body.version,
            claim=ANNOUNCEMENTS_OF_TOKEN[body.claim],
        )
        return await command_answer(
            partial(tables.shorten, actor_of(request), command),
            presence,
            table_id,
            response,
        )


async def _actor_command_answer[Command](
    run: Callable[[Actor, Command, Attendance], CommandResult | None],
    command: Command,
    request: Request,
    presence: Presence,
    table_id: str,
    response: Response,
) -> Response | TableAnswer:
    """`command_answer` for a command the request's session actor gives."""
    return await command_answer(partial(run, actor_of(request), command), presence, table_id, response)


def _add_play_open(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_PLAY_OPEN_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=PLAY_OPEN_MARK,
    )
    async def play_open(
        table_id: TableIdInPath, body: PlayOpenRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Play open as an opponent: show that the declarer can take no further trick. If so, the game ends for the
        opponents; if not, the declarer is asked (agree_to_give_up or decline_give_up).
        """
        return await _actor_command_answer(
            tables.play_open,
            PlayOpenCommand(command_id=body.command_id, table_id=table_id, version=body.version),
            request,
            presence,
            table_id,
            response,
        )


def _add_agree_to_give_up(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_GIVE_UP_AGREE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=AGREE_TO_GIVE_UP_MARK,
    )
    async def agree_to_give_up(
        table_id: TableIdInPath, body: AgreeToGiveUpRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say yes to the give-up, shortening or open play your ask names; the game ends at once. This cannot be
        undone.
        """
        command = AgreeToGiveUpCommand(command_id=body.command_id, table_id=table_id, version=body.version)
        return await command_answer(
            partial(tables.agree_to_give_up, actor_of(request), command),
            presence,
            table_id,
            response,
        )


def _add_decline_give_up(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_GIVE_UP_DECLINE_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=DECLINE_GIVE_UP_MARK,
    )
    async def decline_give_up(
        table_id: TableIdInPath, body: DeclineGiveUpRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say no to the give-up, shortening or open play your ask names: play goes on and the request counts as not
        made.
        """
        command = DeclineGiveUpCommand(command_id=body.command_id, table_id=table_id, version=body.version)
        return await command_answer(
            partial(tables.decline_give_up, actor_of(request), command),
            presence,
            table_id,
            response,
        )


def _add_throw_down(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_THROW_DOWN_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=THROW_DOWN_CARDS_MARK,
    )
    async def throw_down_cards(
        table_id: TableIdInPath, body: ThrowDownRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Throw your cards down and end the game at once for your side; this cannot be undone. Your side keeps its
        completed tricks, the rest counts for the other side.
        """
        command = ThrowDownCommand(command_id=body.command_id, table_id=table_id, version=body.version)
        return await command_answer(
            partial(tables.throw_down, actor_of(request), command),
            presence,
            table_id,
            response,
        )
