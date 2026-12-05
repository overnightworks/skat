from typing import TYPE_CHECKING, Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.auction_plans import AUCTION_PLAN, AUCTION_STEP, AuctionPlanCommand
from skat.table.records import AuctionPlan, BidLimit, JumpTo, PassAhead, PlanMode
from skat.web.command_routes import command_route, command_router
from skat.web.mcp import (
    AUCTION_BID_MARK,
    AUCTION_HOLD_MARK,
    AUCTION_PASS_MARK,
    AUCTION_PLAN_MARK,
    AUCTION_PLAY_MARK,
)
from skat.web.tables import CommandRequest, PlanKind, TableIdInPath, TableVersion

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A bid, hold, pass or play on a table's auction: `TABLES_PATH/{table_id}` plus the step's suffix.
TABLE_AUCTION_BID_SUFFIX: Final = "/auction/bid"
TABLE_AUCTION_HOLD_SUFFIX: Final = "/auction/hold"
TABLE_AUCTION_PASS_SUFFIX: Final = "/auction/pass"  # noqa: S105 - the word for dropping out of the auction and no password
TABLE_AUCTION_PLAY_SUFFIX: Final = "/auction/play"
# A player's own plan for the auction: `TABLES_PATH/{table_id}` plus this.
TABLE_AUCTION_PLAN_SUFFIX: Final = "/auction/plan"


class _AuctionStepRequest(CommandRequest):
    """A client names only the step and the version it saw: its seat and position come from the session."""

    version: TableVersion

    def command_of(self, table_id: str, action: AuctionAction, value: int | None = None) -> AuctionCommand:
        return AuctionCommand(
            command_id=self.command_id, table_id=table_id, version=self.version, action=action, value=value
        )


class BidRequest(_AuctionStepRequest):
    value: Annotated[int, Field(strict=True)]


class _LimitBody(BaseModel):
    """A limit: one value of the bid ladder, `ask` unless the player fixes it."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal[PlanKind.LIMIT]
    value: Annotated[int, Field(strict=True)]
    mode: PlanMode = PlanMode.ASK


class _PassAheadBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal[PlanKind.PASS]


class _JumpBody(BaseModel):
    """A jump: one value of the bid ladder the player names at once as the next bid of their own turn."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal[PlanKind.JUMP]
    value: Annotated[int, Field(strict=True)]


_PlanBody = Annotated[_LimitBody | _PassAheadBody | _JumpBody, Field(discriminator="kind")]


class AuctionPlanRequest(CommandRequest):
    """A player's plan, or null to take it back: no version, since a plan made off turn must not race another player's
    step; its seat comes from the session.
    """

    plan: _PlanBody | None


def _plan_of(body: _PlanBody | None) -> AuctionPlan | None:
    if isinstance(body, _LimitBody):
        return BidLimit(body.value, body.mode)
    if isinstance(body, _JumpBody):
        return JumpTo(body.value)
    return None if body is None else PassAhead()


@command_route(TABLE_AUCTION_BID_SUFFIX, AUCTION_STEP, AUCTION_BID_MARK)
def bid(table_id: TableIdInPath, body: BidRequest) -> AuctionCommand:
    """Bid a value in the auction, on your turn as the bidder: the ask's `next_bid` or higher."""
    return body.command_of(table_id, AuctionAction.BID, body.value)


@command_route(TABLE_AUCTION_HOLD_SUFFIX, AUCTION_STEP, AUCTION_HOLD_MARK)
def hold(table_id: TableIdInPath, body: _AuctionStepRequest) -> AuctionCommand:
    """Hold the bid that stands in the auction, on your turn as the responder."""
    return body.command_of(table_id, AuctionAction.HOLD)


@command_route(TABLE_AUCTION_PASS_SUFFIX, AUCTION_STEP, AUCTION_PASS_MARK)
def pass_(table_id: TableIdInPath, body: _AuctionStepRequest) -> AuctionCommand:
    """Pass in the auction: you are out and take no further step of it."""
    return body.command_of(table_id, AuctionAction.PASS)


@command_route(TABLE_AUCTION_PLAY_SUFFIX, AUCTION_STEP, AUCTION_PLAY_MARK)
def play(table_id: TableIdInPath, body: _AuctionStepRequest) -> AuctionCommand:
    """Say „Spielen“ as the forehand, once both others passed, to play the lowest game value. It is no card: a card
    goes through play_card.
    """
    return body.command_of(table_id, AuctionAction.PLAY)


@command_route(TABLE_AUCTION_PLAN_SUFFIX, AUCTION_PLAN, AUCTION_PLAN_MARK)
def plan(table_id: TableIdInPath, body: AuctionPlanRequest) -> AuctionPlanCommand:
    """Set, change or clear your private auction plan: „halten bis“ a limit, fixed or ask, „Weg“ ahead as a pass, or
    a jump to one value; null clears it. The table steps for you as the plan says: a fixed limit passes above it, an
    ask limit waits for you there, and a jump names its value at once as your next bid, with no value between, when
    that is above the standing bid then; a jump that cannot be said waits for you.
    """
    return AuctionPlanCommand(command_id=body.command_id, table_id=table_id, plan=_plan_of(body.plan))


def create_auction_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(tables, presence, reactions, bid, hold, pass_, play, plan)
