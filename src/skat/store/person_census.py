"""What an erasure would remove or change about a person, as counts, from what the store's one read found."""

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from sqlalchemy import ARRAY
from webauth.ports import KindCount, OthersAction, OthersCount, PersonCounts

from skat.store.schema import member_book
from skat.table.leaving import without_leaver
from skat.table.rules import hand_ended

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from datetime import datetime

    from sqlalchemy import Column, Row, Table

    from skat.store.person_export import PersonPlaces


class Kind(StrEnum):
    """The words the people routes count by."""

    ACCOUNT = "account"
    RULE_SET = "rule_set"
    PUSH_SUBSCRIPTION = "push_subscription"
    AUCTION_PLAN = "auction_plan"
    RECEIPT = "receipt"
    CHAIR = "chair"
    CHAIR_HOLD = "chair_hold"
    INVITATION = "invitation"
    AGENT = "agent"
    GAME = "game"
    PASSED_IN_HAND = "passed_in_hand"
    TABLE = "table"
    HAND = "hand"


@dataclass(frozen=True)
class Counted:
    """What an erasure does to a row that names her: the row is of her own, or, with an `action`, others keep it."""

    kind: Kind
    action: OthersAction | None = None


REDACTED_INVITATION: Final = Counted(Kind.INVITATION, OthersAction.REDACT)
_ENDED_INVITATION: Final = Counted(Kind.INVITATION, OthersAction.END)


def call_is_open(row: Row[Any], now: datetime) -> bool:
    """Whether the row of the member book holds a call that still runs."""
    return row.invitation_id is not None and now < row.invitation_expires_at


def _names(row: Row[Any], column: Column[Any], subject: str) -> bool:
    value = getattr(row, column.name)
    return subject in value if isinstance(column.type, ARRAY) else value == subject


def _of_row(
    table: Table, row: Row[Any], declared: Mapping[Column[Any], Counted], subject: str, now: datetime
) -> Iterable[Counted]:
    """Each different thing that happens to the row, however many of its columns name her. A call that is still open
    ends: for its owner and inviter in place of the redaction, for its agent beside its own row.
    """
    found = dict.fromkeys(
        counted for column, counted in declared.items() if column.table is table and _names(row, column, subject)
    )
    if table is member_book and call_is_open(row, now):
        found.pop(REDACTED_INVITATION, None)
        found[_ENDED_INVITATION] = None
    return found


def census_of(places: PersonPlaces, declared: Mapping[Column[Any], Counted], now: datetime) -> PersonCounts:
    """The counts of what the read found, by what `declared` says happens to a row each id column names her in. Every
    kind of her own is listed, zeros included; what others keep is listed where there is some.
    """
    counted = Counter(
        each
        for table, rows in places.rows.items()
        for row in rows
        for each in _of_row(table, row, declared, places.subject, now)
    )
    counted[Counted(Kind.RECEIPT, OthersAction.REDACT)] += len(places.receipts_of_others)
    # A table is redacted only where it still stores a name of hers; an ended one she opened stores no opener.
    counted[Counted(Kind.TABLE, OthersAction.REDACT)] += sum(
        each.opener_name is not None or each.closed_by_name is not None for each in places.tables
    )
    counted[Counted(Kind.HAND, OthersAction.END)] += sum(
        hand_ended(table, without_leaver(table, places.subject))
        for table in (*places.live_tables, *places.agents_tables)
    )
    own_kinds = dict.fromkeys(each.kind for each in declared.values() if each.action is None)
    return PersonCounts(
        kinds=tuple(KindCount(kind.value, counted[Counted(kind)]) for kind in own_kinds),
        affects_others=tuple(
            OthersCount(each.kind.value, number, each.action)
            for each, number in counted.items()
            if each.action is not None and number
        ),
    )
