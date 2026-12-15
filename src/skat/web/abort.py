from typing import TYPE_CHECKING, Final

from skat.table.hand_abort import AGREE_TO_ABORT, REFUSE_TO_ABORT, AbortVoteCommand
from skat.web.command_routes import command_route, command_router
from skat.web.mcp import AGREE_TO_ABORT_HAND_MARK, REFUSE_TO_ABORT_HAND_MARK
from skat.web.tables import CommandRequest, TableIdInPath  # noqa: TC001 - FastAPI reads the mapping's parameter types at runtime

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A yes to aborting the running hand: `TABLES_PATH/{table_id}` plus this.
TABLE_ABORT_AGREE_SUFFIX: Final = "/abort/agree"
# A no to aborting the running hand: `TABLES_PATH/{table_id}` plus this.
TABLE_ABORT_REFUSE_SUFFIX: Final = "/abort/refuse"


@command_route(TABLE_ABORT_AGREE_SUFFIX, AGREE_TO_ABORT, AGREE_TO_ABORT_HAND_MARK)
def agree_to_abort_hand(table_id: TableIdInPath, body: CommandRequest) -> AbortVoteCommand:
    """Say yes to aborting the running hand while one of its chairs is open. The first yes proposes it; the hand
    ends once more than half of the seated chairs said yes.
    """
    return AbortVoteCommand(command_id=body.command_id, table_id=table_id)


@command_route(TABLE_ABORT_REFUSE_SUFFIX, REFUSE_TO_ABORT, REFUSE_TO_ABORT_HAND_MARK)
def refuse_to_abort_hand(table_id: TableIdInPath, body: CommandRequest) -> AbortVoteCommand:
    """Say no to the proposal to abort the running hand: the proposal goes."""
    return AbortVoteCommand(command_id=body.command_id, table_id=table_id)


def create_abort_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(tables, presence, reactions, agree_to_abort_hand, refuse_to_abort_hand)
