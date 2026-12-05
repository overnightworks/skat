from typing import TYPE_CHECKING

from agents.calling import CallOutcome, ControlOutcome, EndedCall, control_outcome
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from skat.store.schema import member_book
from skat.table.member_place import BookEntry, OpenInvitation
from skat.table.records import TableId

if TYPE_CHECKING:
    from sqlalchemy import ColumnElement, Row
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.schema import Column

__all__ = ["accounts_at", "forget_table", "locked_entries_at", "locked_entries_of", "locked_entry", "save_entry"]


# The column keeps the control's token of the outcome, which names one call outcome each.
_CALL_OUTCOMES = {control_outcome(outcome): outcome for outcome in CallOutcome}


def _entry_of(row: Row[tuple[str, str, int, str | None, object, str | None, str | None, str | None]]) -> BookEntry:
    table_id = TableId(row.table_id)
    if row.ended_outcome is not None:
        ended_call = EndedCall(
            inviter=row.inviter_account,
            outcome=_CALL_OUTCOMES[ControlOutcome(row.ended_outcome)],
            at=row.invitation_expires_at,
        )
        return BookEntry(table_id, row.agent_account, row.epoch, ended_call=ended_call)
    if row.invitation_id is None:
        return BookEntry(table_id, row.agent_account, row.epoch)
    invitation = OpenInvitation(row.invitation_id, row.invitation_expires_at, row.owner_account, row.inviter_account)
    return BookEntry(table_id, row.agent_account, row.epoch, invitation)


def locked_entry(connection: Connection, table_id: str, agent_account: str) -> BookEntry | None:
    row = connection.execute(
        select(member_book)
        .where(member_book.c.table_id == table_id, member_book.c.agent_account == agent_account)
        .with_for_update()
    ).one_or_none()
    return None if row is None else _entry_of(row)


def _locked_entries(connection: Connection, where: ColumnElement[bool], order_by: Column[str]) -> tuple[BookEntry, ...]:
    rows = connection.execute(select(member_book).where(where).order_by(order_by).with_for_update())
    return tuple(_entry_of(row) for row in rows)


def locked_entries_of(connection: Connection, agent_account: str) -> tuple[BookEntry, ...]:
    return _locked_entries(connection, member_book.c.agent_account == agent_account, member_book.c.table_id)


def locked_entries_at(connection: Connection, table_id: str) -> tuple[BookEntry, ...]:
    return _locked_entries(connection, member_book.c.table_id == table_id, member_book.c.agent_account)


def _values_of(entry: BookEntry) -> dict[str, object]:
    values: dict[str, object] = {
        "epoch": entry.epoch,
        "invitation_id": None,
        "invitation_expires_at": None,
        "owner_account": None,
        "inviter_account": None,
        "ended_outcome": None,
    }
    if (invitation := entry.invitation) is not None:
        values |= {
            "invitation_id": invitation.id,
            "invitation_expires_at": invitation.expires_at,
            "owner_account": invitation.owner_account,
            "inviter_account": invitation.inviter_account,
        }
    if (ended_call := entry.ended_call) is not None:
        values |= {
            "invitation_expires_at": ended_call.at,
            "inviter_account": ended_call.inviter,
            "ended_outcome": control_outcome(ended_call.outcome).value,
        }
    return values


def save_entry(connection: Connection, entry: BookEntry) -> None:
    values = _values_of(entry)
    insertion = insert(member_book).values(table_id=entry.table_id.value, agent_account=entry.agent_account, **values)
    connection.execute(
        insertion.on_conflict_do_update(
            index_elements=[member_book.c.table_id, member_book.c.agent_account], set_=values
        )
    )


def accounts_at(connection: Connection, table_id: str) -> frozenset[str]:
    return frozenset(
        connection.execute(select(member_book.c.agent_account).where(member_book.c.table_id == table_id)).scalars()
    )


def forget_table(connection: Connection, table_id: str) -> None:
    connection.execute(delete(member_book).where(member_book.c.table_id == table_id))
