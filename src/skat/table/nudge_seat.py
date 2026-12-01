"""The nudge as a command of the table: decided under the table's row lock from the stored record, stored on the nudged
chair, with no new version and no receipt. A retry carries the count it saw, so it makes no second nudge.
"""

import copy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from skat.table.nudging import NudgeRefusal, NudgeRequest, is_retry, nudge_refusal
from skat.table.records import EndedTable, Nudges, TableId, TableRecord
from skat.table.rules import present_at
from skat.table.views import TableView, view_of

if TYPE_CHECKING:
    from datetime import datetime

    from skat.table.records import Actor
    from skat.table.rules import Attendance
    from skat.table.transactions import TableTransactions

__all__ = ["NudgeResult", "nudge_seat"]


@dataclass(frozen=True)
class NudgeResult:
    """The table as the nudger sees it after the command, why the nudge was refused if it was, and whether a nudge was
    made now: a retry of one made is no refusal and makes none.
    """

    view: TableView
    refusal: NudgeRefusal | None
    made: bool


def nudge_seat(
    transactions: TableTransactions,
    actor: Actor,
    table_id: str,
    request: NudgeRequest,
    attendance: Attendance,
    now: datetime,
) -> NudgeResult | None:
    """Nudge the seat `request` names for the actor's chair at `now`, if the rules allow it; None for a table that is
    not there. An ended table refuses as a version that is not the table's.
    """
    identifier = TableId.parse(table_id)
    if identifier is None:
        return None
    with transactions.begin() as transaction:
        table = transaction.locked_table(identifier)
        if table is None:
            ended = transaction.table(identifier)
            if not isinstance(ended, EndedTable):
                return None
            view = view_of(ended, actor.account_id, attendance.streams, now)
            return NudgeResult(view, NudgeRefusal.STALE_VERSION, made=False)
        view = view_of(table, actor.account_id, present_at(table, attendance), now)
        refusal = nudge_refusal(view, request, now)
        if refusal is not None or is_retry(view, request):
            return NudgeResult(view, refusal, made=False)
        nudger = next(chair.seat for chair in view.chairs if chair.is_mine)
        earlier = next(chair.nudges for chair in view.chairs if chair.seat == request.seat)
        nudged = Nudges(table.version, (*(() if earlier is None else earlier.nudgers), nudger), now)
        transaction.save_nudges(identifier, request.seat, nudged)
    return NudgeResult(_viewed_with(table, request.seat, nudged, actor, attendance, now), None, made=True)


def _viewed_with(
    table: TableRecord, seat: int, nudged: Nudges, actor: Actor, attendance: Attendance, now: datetime
) -> TableView:
    chairs = tuple(replace(chair, nudges=nudged) if chair.seat == seat else chair for chair in table.chairs)
    after = copy.replace(table, chairs=chairs)
    return view_of(after, actor.account_id, present_at(after, attendance), now)
