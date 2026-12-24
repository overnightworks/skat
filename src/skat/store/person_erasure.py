"""The writes of an erasure of one person or agent over what the store's one read found, in the transaction the
caller holds: what is theirs alone goes, and a row others keep stops naming them. The caller has locked every table a
found row belongs to.
"""

import secrets
from collections import defaultdict
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any

from sqlalchemy import any_, case, delete, func, literal, null, or_, update

from skat.store.chair_rows import keep_values, turn_state_values
from skat.store.game_list import game_list, seat_id_and_name_columns
from skat.store.passed_in_hands import passed_in_hands
from skat.store.person_census import call_is_open
from skat.store.schema import accounts, chairs, member_book, receipts, tables
from skat.store.tables import table_transaction_on
from skat.table.leaving import without_leaver
from skat.table.member_place import agents_seated_at
from skat.table.records import SendAway, TableRecord
from skat.table.send_away import SEND_AWAY_COMMAND, save_book_after_send_away, send_away_payload
from skat.table.transactions import save_traced

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from datetime import datetime

    from sqlalchemy import Column, Table
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql import Executable

    from skat.store.person_census import Counted
    from skat.store.person_export import NamedTable, PersonPlaces
    from skat.table.transactions import TableTransaction


@dataclass(frozen=True)
class Departed:
    """What an erasure leaves to be told once it has committed: each table it saved, before and after, every table at
    which a row others keep changed, and the agents whose open call it cleared.
    """

    saved: tuple[tuple[TableRecord, TableRecord], ...]
    changed_tables: frozenset[str]
    called_off: frozenset[str]


def erase_person(
    connection: Connection, places: PersonPlaces, declared: Mapping[Column[Any], Counted], now: datetime
) -> Departed:
    """Erase the subject of `places`; `declared` says of each id column whether a row it names them in is theirs."""
    subject = places.subject
    called_off = frozenset(
        row.agent_account
        for row in places.rows[member_book]
        if subject in (row.owner_account, row.inviter_account) and call_is_open(row, now)
    )
    # Drawn once per table, so that both seat lists and a send-away of a table hold the same one.
    marks: defaultdict[str, str] = defaultdict(partial(secrets.token_hex, 16))
    found = (*places.live_tables, *places.agents_tables)
    # Standing up writes the record as read, its stored games and its chairs' marks included, so it comes first.
    saved = _stand_up(table_transaction_on(connection), found, subject, now)
    changed = {after.id.value for _, after in saved}
    changed |= _clear_chair_words(connection, subject)
    changed |= _clear_hand_holds(connection, subject, places.names)
    changed |= _clear_calls(connection, subject)
    changed |= _mark_seats(connection, places, marks)
    changed |= _redact_receipts(connection, places, marks)
    changed |= _clear_table_names(connection, places.tables)
    _delete_own_rows(connection, declared, subject)
    return Departed(saved, frozenset(changed), called_off)


def _stand_up(
    transaction: TableTransaction, found: Iterable[TableRecord], subject: str, now: datetime
) -> tuple[tuple[TableRecord, TableRecord], ...]:
    saved: list[tuple[TableRecord, TableRecord]] = []
    for before in found:
        after = without_leaver(before, subject)
        if after.version == before.version:
            continue
        stored = save_traced(transaction, before, after, None, played_at=None, now=now)
        for agent in agents_seated_at(before) - agents_seated_at(after):
            save_book_after_send_away(transaction, before.id, agent)
        saved.append((before, stored))
    return tuple(saved)


def _tables_of(connection: Connection, statement: Executable) -> set[str]:
    """Run the update, which answers the table id of each row it changed."""
    return set(connection.execute(statement).scalars())


def _clear_chair_words(connection: Connection, subject: str) -> set[str]:
    """What a chair keeps of what the subject said, read only while they sat there, goes with the columns it speaks
    for.
    """
    changed: set[str] = set()
    for account, cleared in (
        (chairs.c.turn_state_account, turn_state_values(None)),
        (chairs.c.continue_account, {"continue_account": None}),
        (chairs.c.keep_account, keep_values(None)),
    ):
        changed |= _tables_of(
            connection, update(chairs).where(account == subject).values(**cleared).returning(chairs.c.table_id)
        )
    return changed


def _clear_hand_holds(connection: Connection, subject: str, names: frozenset[str]) -> set[str]:
    """Take the subject out of every chair they left in a running hand, and their name from a chair that shows it."""
    return _tables_of(
        connection,
        update(chairs)
        .where(literal(subject) == any_(chairs.c.held_in_hand))
        .values(
            held_in_hand=func.array_remove(chairs.c.held_in_hand, subject),
            former_holder_name=case(
                (chairs.c.former_holder_name.in_(names), null()), else_=chairs.c.former_holder_name
            ),
        )
        .returning(chairs.c.table_id),
    )


def _clear_calls(connection: Connection, subject: str) -> set[str]:
    """Clear the call, open or ended, that names the subject as its owner or inviter; the row keeps its epoch."""
    return _tables_of(
        connection,
        update(member_book)
        .where(or_(member_book.c.owner_account == subject, member_book.c.inviter_account == subject))
        .values(
            invitation_id=None,
            invitation_expires_at=None,
            owner_account=None,
            inviter_account=None,
            ended_outcome=None,
        )
        .returning(member_book.c.table_id),
    )


def _mark_seats(connection: Connection, places: PersonPlaces, marks: Mapping[str, str]) -> set[str]:
    """Put the table's mark for the subject's account at each seat of theirs in a finished game or a passed-in hand,
    and no name.
    """
    changed: set[str] = set()
    rows: Table
    for rows in (game_list, passed_in_hands):
        for account, name in seat_id_and_name_columns(rows):
            table_ids = {row.table_id for row in places.rows[rows] if getattr(row, account.name) == places.subject}
            for table_id in table_ids:
                connection.execute(
                    update(rows)
                    .where(rows.c.table_id == table_id, account == places.subject)
                    .values({account: marks[table_id], name: None})
                )
            changed |= table_ids
    return changed


def _redact_receipts(connection: Connection, places: PersonPlaces, marks: Mapping[str, str]) -> set[str]:
    """Others' receipts keep their outcome: one of the subject's names goes as a chair's holder, and the account a
    send-away names becomes the table's mark.
    """
    for row in places.receipts_of_others:
        values: dict[str, str | None] = {}
        if row.holder in places.names:
            values["holder"] = None
        if row.command == SEND_AWAY_COMMAND and row.payload == send_away_payload(
            SendAway(row.command_id, row.table_id, places.subject)
        ):
            values["payload"] = send_away_payload(SendAway(row.command_id, row.table_id, marks[row.table_id]))
        connection.execute(
            update(receipts)
            .where(receipts.c.account_id == row.account_id, receipts.c.command_id == row.command_id)
            .values(values)
        )
    return {row.table_id for row in places.receipts_of_others}


def _clear_table_names(connection: Connection, named: Sequence[NamedTable]) -> set[str]:
    changed: set[str] = set()
    for each in named:
        cleared = {
            column: None
            for column, stored in (("opener_name", each.opener_name), ("closed_by_name", each.closed_by_name))
            if stored is not None
        }
        if cleared:
            connection.execute(update(tables).where(tables.c.id == each.table_id).values(cleared))
            changed.add(each.table_id)
    return changed


def _delete_own_rows(connection: Connection, declared: Mapping[Column[Any], Counted], subject: str) -> None:
    """Delete every row that is the subject's own; a chair is no row of theirs to delete, and the account goes last."""
    own = [column for column, counted in declared.items() if counted.action is None and column.table is not chairs]
    for column in sorted(own, key=lambda column: column.table is accounts):
        connection.execute(delete(column.table).where(column == subject))
