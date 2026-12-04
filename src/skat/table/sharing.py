"""Who may share a table with an agent: a person not known to have said yes to agents and an agent never sit at one
table. `agents.sharing` decides over the list platform serves; this module gathers who is at the table, which is the
people who hold a chair or an open stream there, and what the person's join or the agent's seating comes to.

The table knows its agents from how it seated them, never from the list. An app that holds no list source has not
adopted the admission and decides as before.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from agents.sharing import Admission, shares_with_agents
from agents.turn import Principal

from skat.table.member_place import agents_seated_at
from skat.table.records import OccupantKind, Refusal
from skat.table.rules import seated_people

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from datetime import datetime

    from agents.sharing import SharingList

    from skat.table.records import Actor, TableRecord
    from skat.table.rules import Attendance

__all__ = ["Sharing", "agent_admission", "join_admission", "sharing_refusal"]

_REFUSALS: Final[dict[Admission | None, Refusal]] = {
    Admission.NOT_KNOWN_YES: Refusal.NOT_EVERYONE_AGREED,
    Admission.NO_LIST: Refusal.NO_SHARING_LIST,
}


@dataclass(frozen=True)
class Sharing:
    """The list platform serves, as the host reads it now (None while it holds no valid list), and the issuer whose
    accounts it names.
    """

    current_list: Callable[[], SharingList | None]
    issuer: str

    def admission(self, people: Iterable[str], now: datetime) -> Admission:
        """Whether every one of the accounts is known yes; an account is the subject of its person."""
        principals = [Principal(iss=self.issuer, sub=account) for account in people]
        return shares_with_agents(self.current_list(), principals, now, unidentified=0)


def agent_admission(
    sharing: Sharing | None, table: TableRecord, attendance: Attendance, now: datetime
) -> Admission | None:
    """Whether every person at the table is known yes, which an agent's call, accept or seating asks; None where the
    app has not adopted the admission.
    """
    if sharing is None:
        return None
    people = (attendance.streams | seated_people(table)) - agents_seated_at(table) - attendance.agents
    return sharing.admission(people, now)


def join_admission(
    sharing: Sharing | None, table: TableRecord, joiner: Actor, attendance: Attendance, now: datetime
) -> Admission | None:
    """What the joiner's seating at the table comes to: for an agent, whether every person at the table is known yes;
    for a person, whether she is, where an agent sits. None where the app has not adopted the admission and for a
    person at a table where no agent sits.
    """
    if joiner.kind is OccupantKind.AGENT:
        return agent_admission(sharing, table, attendance, now)
    if sharing is None or not agents_seated_at(table):
        return None
    return sharing.admission([joiner.account_id], now)


def sharing_refusal(admission: Admission | None) -> Refusal | None:
    """The refusal of a sit that the admission is, None for an admission that admits and for none."""
    return _REFUSALS.get(admission)
