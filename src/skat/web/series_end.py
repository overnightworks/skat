from typing import TYPE_CHECKING, Final

from skat.table.series_end import AGREE_TO_END_SERIES, END_ANSWER_SECONDS, REFUSE_TO_END_SERIES, SeriesEndCommand
from skat.web.command_routes import command_route, command_router
from skat.web.mcp import AGREE_TO_END_SERIES_MARK, REFUSE_TO_END_SERIES_MARK
from skat.web.tables import CommandRequest, TableIdInPath  # noqa: TC001 - FastAPI reads the mapping's parameter types at runtime

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence
    from skat.web.tables import TableAnswer

# A yes to ending the series early: `TABLES_PATH/{table_id}` plus this.
TABLE_SERIES_END_AGREE_SUFFIX: Final = "/series-end/agree"
# A no to ending the series early: `TABLES_PATH/{table_id}` plus this.
TABLE_SERIES_END_REFUSE_SUFFIX: Final = "/series-end/refuse"


async def _watch_end_proposal(presence: Presence, answer: TableAnswer) -> None:  # NOSONAR(S7503) AfterAnswer is awaited
    # Another timer for the same proposal finds its minute not over yet, or the proposal gone.
    if answer.series is not None and answer.series.end_proposal is not None:
        presence.end_answer_watch.watch(answer.id, END_ANSWER_SECONDS)


async def _deal_after_proposal(presence: Presence, answer: TableAnswer) -> None:
    # The proposal held the next deal back; a replay asks again, so a deal lost after the first commit follows.
    await presence.deal_after_hand(answer.id, passed_in=answer.passed_in is not None, result=answer.result is not None)


@command_route(TABLE_SERIES_END_AGREE_SUFFIX, AGREE_TO_END_SERIES, AGREE_TO_END_SERIES_MARK, then=_watch_end_proposal)
def agree_to_end_series(table_id: TableIdInPath, body: CommandRequest) -> SeriesEndCommand:
    """Say yes to ending a table's series early, between games. With no proposal standing this proposes the end; the
    series ends only when every seat said yes, and a seat that says no or stays silent for a minute counts as no.
    """
    return SeriesEndCommand(command_id=body.command_id, table_id=table_id)


@command_route(
    TABLE_SERIES_END_REFUSE_SUFFIX, REFUSE_TO_END_SERIES, REFUSE_TO_END_SERIES_MARK, then=_deal_after_proposal
)
def refuse_to_end_series(table_id: TableIdInPath, body: CommandRequest) -> SeriesEndCommand:
    """Say no to the proposal to end the series early: the proposal ends and the series plays on."""
    return SeriesEndCommand(command_id=body.command_id, table_id=table_id)


def create_series_end_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(tables, presence, reactions, agree_to_end_series, refuse_to_end_series)
