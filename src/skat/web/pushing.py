from typing import TYPE_CHECKING, Annotated, Final

from pydantic import Field

from skat.engine.declaration import SKAT_SIZE
from skat.engine.tricks import TRICKS_IN_A_GAME
from skat.table.pushing import PUSHING_STEP, PushingCommand, PushingKind
from skat.web.command_routes import command_route, command_router
from skat.web.mcp import (
    RAMSCH_DECLARE_GRAND_HAND_MARK,
    RAMSCH_PUSH_SKAT_MARK,
    RAMSCH_PUT_BACK_CARDS_MARK,
    RAMSCH_TAKE_SKAT_MARK,
)
from skat.web.tables import CardChoice, CommandRequest, TableIdInPath, TableVersion, card_of

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.engine.cards import Card
    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A seat's step of a Ramsch's stage on a table: `TABLES_PATH/{table_id}` plus the step's suffix.
TABLE_PUSHING_TAKE_SUFFIX: Final = "/pushing/take"
TABLE_PUSHING_PUT_BACK_SUFFIX: Final = "/pushing/put-back"
TABLE_PUSHING_PUSH_SUFFIX: Final = "/pushing/push"
TABLE_PUSHING_GRAND_HAND_SUFFIX: Final = "/pushing/grand-hand"


class _PushingRequest(CommandRequest):
    """A client names only the version it saw: its seat and position come from the session."""

    version: TableVersion

    def command_of(self, table_id: str, kind: PushingKind, cards: tuple[Card, ...] = ()) -> PushingCommand:
        return PushingCommand(
            command_id=self.command_id, table_id=table_id, version=self.version, kind=kind, cards=cards
        )


class PutBackRequest(_PushingRequest):
    """The engine refuses a wrong count; the cap is the most a seat can hold after the take, so a body stays small."""

    cards: Annotated[list[CardChoice], Field(max_length=TRICKS_IN_A_GAME + SKAT_SIZE)]


@command_route(TABLE_PUSHING_TAKE_SUFFIX, PUSHING_STEP, RAMSCH_TAKE_SKAT_MARK)
def take(table_id: TableIdInPath, body: _PushingRequest) -> PushingCommand:
    """Take the skat into your hand in the stage before a Ramsch, which then holds twelve cards;
    ramsch_put_back_cards follows.
    """
    return body.command_of(table_id, PushingKind.TAKE)


@command_route(TABLE_PUSHING_PUT_BACK_SUFFIX, PUSHING_STEP, RAMSCH_PUT_BACK_CARDS_MARK)
def put_back(table_id: TableIdInPath, body: PutBackRequest) -> PushingCommand:
    """Put two cards back as the skat after taking it in the stage before a Ramsch, any two the ask names, sent as
    `cards`; the next seat meets them as the skat.
    """
    return body.command_of(table_id, PushingKind.PUT_BACK, tuple(card_of(card) for card in body.cards))


@command_route(TABLE_PUSHING_PUSH_SUFFIX, PUSHING_STEP, RAMSCH_PUSH_SKAT_MARK)
def push(table_id: TableIdInPath, body: _PushingRequest) -> PushingCommand:
    """Push the skat on unseen to the next seat in the stage before a Ramsch; where the table's rule doubles, each
    push doubles the Ramsch's score.
    """
    return body.command_of(table_id, PushingKind.PUSH)


@command_route(TABLE_PUSHING_GRAND_HAND_SUFFIX, PUSHING_STEP, RAMSCH_DECLARE_GRAND_HAND_MARK)
def declare_grand_hand(table_id: TableIdInPath, body: _PushingRequest) -> PushingCommand:
    """Declare a Grand Hand instead of the Ramsch, before looking at the skat, where the table allows it: you play
    alone at the lowest bid and the Ramsch is off.
    """
    return body.command_of(table_id, PushingKind.GRAND_HAND)


def create_pushing_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(tables, presence, reactions, take, put_back, push, declare_grand_hand)
