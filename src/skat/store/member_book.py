from typing import TYPE_CHECKING, Any

from agents.calling import BookEntry, CallOutcome, ControlOutcome, EndedCall, OpenInvitation, control_outcome
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from skat.store.schema import member_book
from skat.table.records import TableId

if TYPE_CHECKING:
    from sqlalchemy import ColumnElement, Row
    from sqlalchemy.engine import Connection, CursorResult
    from sqlalchemy.sql.schema import Column

__all__ = ["accounts_at", "forget_table", "locked_entries_at", "locked_entries_of", "locked_entry", "save_entry"]


# The column keeps the control's token of the outcome, which names one call outcome each.
_CALL_OUTCOMES = {control_outcome(outcome): outcome for outcome in CallOutcome}


def _entry_of(row: Row[tuple[str, str, int, str | None, object, str | None, str | None, str | None]]) -> BookEntry:
    if row.ended_outcome is not None:
        ended_call = EndedCall(
            inviter=row.inviter_account,
            outcome=_CALL_OUTCOMES[ControlOutcome(row.ended_outcome)],
            at=row.invitation_expires_at,
        )
        return BookEntry(epoch=row.epoch, ended_call=ended_call)
    if row.invitation_id is None:
        return BookEntry(epoch=row.epoch)
    # The owner's presence is judged at the table, so where the invitation is bound is the row's own key.
    invitation = OpenInvitation(
        id=row.invitation_id,
        expires_at=row.invitation_expires_at,
        owner=row.owner_account,
        bound_to=row.table_id,
        inviter=row.inviter_account,
    )
    return BookEntry(epoch=row.epoch, invitation=invitation)


def locked_entry(connection: Connection, table_id: str, agent_account: str) -> BookEntry | None:
    row = connection.execute(
        select(member_book)
        .where(member_book.c.table_id == table_id, member_book.c.agent_account == agent_account)
        .with_for_update()
    ).one_or_none()
    return None if row is None else _entry_of(row)


def _locked_rows(connection: Connection, where: ColumnElement[bool], order_by: Column[str]) -> CursorResult[Any]:
    return connection.execute(select(member_book).where(where).order_by(order_by).with_for_update())


def locked_entries_of(connection: Connection, agent_account: str) -> dict[TableId, BookEntry]:
    rows = _locked_rows(connection, member_book.c.agent_account == agent_account, member_book.c.table_id)
    return {TableId(row.table_id): _entry_of(row) for row in rows}


def locked_entries_at(connection: Connection, table_id: str) -> dict[str, BookEntry]:
    rows = _locked_rows(connection, member_book.c.table_id == table_id, member_book.c.agent_account)
    return {row.agent_account: _entry_of(row) for row in rows}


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
            "owner_account": invitation.owner,
            "inviter_account": invitation.inviter,
        }
    if (ended_call := entry.ended_call) is not None:
        values |= {
            "invitation_expires_at": ended_call.at,
            "inviter_account": ended_call.inviter,
            "ended_outcome": control_outcome(ended_call.outcome).value,
        }
    return values


def save_entry(connection: Connection, table_id: str, agent_account: str, entry: BookEntry) -> None:
    values = _values_of(entry)
    insertion = insert(member_book).values(table_id=table_id, agent_account=agent_account, **values)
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
