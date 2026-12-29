"""The facts of a person's call to an agent, with every fact in the call's favour unless a test changes one."""

from dataclasses import replace
from typing import TYPE_CHECKING

from agents.calling import OpenInvitation, callers_group

from skat.table.member_place import CallFacts, CallOffer, table_offers_of

if TYPE_CHECKING:
    from datetime import datetime

    from agents.calling import BookEntry

    from skat.table.records import TableId, TableRecord


def call_facts(agent_account: str, owner_account: str, inviter_account: str | None = None, **changes) -> CallFacts:
    """A call the table offers: the inviter, by default the owner, is present and holds the owner's group, the agent
    listens and its owner is present. A change replaces the fact of its name.
    """
    facts = CallFacts(
        viewer_account=inviter_account or owner_account,
        viewer_present=True,
        viewer_groups=frozenset({callers_group(owner_account)}),
        agent_account=agent_account,
        agent_listens=True,
        owner_account=owner_account,
        owner_present=True,
    )
    return replace(facts, **changes)


def open_invitation(
    table_id: TableId, invitation_id: str, expires_at: datetime, owner: str, inviter: str
) -> OpenInvitation:
    """An invitation as a table's book holds it, bound to that table, where the owner's presence is judged."""
    return OpenInvitation(
        id=invitation_id, expires_at=expires_at, owner=owner, bound_to=table_id.value, inviter=inviter
    )


def viewer_of(facts: CallFacts) -> dict[str, str | bool | frozenset[str]]:
    """The person's own facts of a call, as the keywords a table's offers are read for."""
    return {
        "viewer_account": facts.viewer_account,
        "viewer_present": facts.viewer_present,
        "viewer_groups": facts.viewer_groups,
    }


def call_offer_of(facts: CallFacts, table: TableRecord, entry: BookEntry | None, now: datetime) -> CallOffer:
    """What one call to an agent comes to now, as the table's offers list it for the call's person."""
    return table_offers_of(table, [facts], [entry], now, **viewer_of(facts)).listed[0]
