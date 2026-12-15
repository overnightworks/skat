from typing import TYPE_CHECKING, Annotated, Final

from pydantic import Field

from skat.engine.declaration import SKAT_SIZE, Declare, PutBack, TakeSkat
from skat.table.declaring import DECLARING_STEP, DeclaringCommand
from skat.web.command_routes import command_route, command_router
from skat.web.declaration_tokens import GAME_TOKENS, AnnouncementToken, GameToken
from skat.web.mcp import DECLARE_GAME_MARK, PUT_BACK_CARDS_MARK, TAKE_SKAT_MARK
from skat.web.tables import ANNOUNCEMENTS_OF_TOKEN, CardChoice, CommandRequest, TableIdInPath, TableVersion, card_of

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.engine.declaration import DeclaringStep
    from skat.table.reacting import ReactionLog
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

    def command_of(self, table_id: str, step: DeclaringStep) -> DeclaringCommand:
        return DeclaringCommand(command_id=self.command_id, table_id=table_id, version=self.version, step=step)


class PutBackRequest(_DeclaringRequest):
    cards: Annotated[list[CardChoice], Field(min_length=SKAT_SIZE, max_length=SKAT_SIZE)]


class DeclareRequest(_DeclaringRequest):
    """`hand=true` is how a Hand game is said: the take the page held back is no server step."""

    game: GameToken
    hand: Annotated[bool, Field(strict=True)]
    ouvert: Annotated[bool, Field(strict=True)]
    announcement: AnnouncementToken


@command_route(TABLE_DECLARING_TAKE_SUFFIX, DECLARING_STEP, TAKE_SKAT_MARK)
def take(table_id: TableIdInPath, body: _DeclaringRequest) -> DeclaringCommand:
    """Take the two skat cards into the declarer's hand, which then holds twelve cards."""
    return body.command_of(table_id, TakeSkat())


@command_route(TABLE_DECLARING_PUT_BACK_SUFFIX, DECLARING_STEP, PUT_BACK_CARDS_MARK)
def put_back(table_id: TableIdInPath, body: PutBackRequest) -> DeclaringCommand:
    """Put two cards back as the skat, any two of the declarer's twelve, sent as `cards`."""
    return body.command_of(table_id, PutBack(tuple(card_of(card) for card in body.cards)))


@command_route(TABLE_DECLARING_DECLARE_SUFFIX, DECLARING_STEP, DECLARE_GAME_MARK)
def declare(table_id: TableIdInPath, body: DeclareRequest) -> DeclaringCommand:
    """Declare the game the declarer plays, and with it start the play of the hand. `hand`, `announcement` and
    `ouvert` take what the ask's `declaring` names; `hand` true holds only before `take_skat`.
    """
    step = Declare(
        _GAME_KINDS[body.game],
        hand=body.hand,
        ouvert=body.ouvert,
        announcement=ANNOUNCEMENTS_OF_TOKEN[body.announcement],
    )
    return body.command_of(table_id, step)


def create_declaring_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(tables, presence, reactions, take, put_back, declare)
