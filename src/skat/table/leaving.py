"""The table once an account and the agents it owns have left it, as an erasure of the account would leave it."""

import copy
from dataclasses import replace
from typing import TYPE_CHECKING

from skat.table.member_place import seated_agents
from skat.table.rules import with_occupant

if TYPE_CHECKING:
    from skat.table.records import TableRecord


def without_leaver(table: TableRecord, account_id: str) -> TableRecord:
    """The table with the chairs of the account and of the agents it owns freed. The yes to an abort of every chair
    that goes is taken back first, so no leaving chair counts in the majority that ends the hand. A chair that stores
    no owner is left alone.
    """
    leaving = {account_id, *(agent.account for agent in seated_agents(table) if agent.owner == account_id)}
    seats = {
        chair.seat for chair in table.chairs if chair.occupant is not None and chair.occupant.account_id in leaving
    }
    after = copy.replace(table, progress=replace(table.progress, abort_yes=table.progress.abort_yes - seats))
    for seat in sorted(seats):
        after = with_occupant(after, seat, None)
    return after
