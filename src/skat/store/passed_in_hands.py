"""The hands all three passed in, at the tables that play „Brötchen und Baguette“: one row per hand, in the order
passed, gone with its series.
"""

from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, Column, ForeignKeyConstraint, SmallInteger, Table, Text, insert, select

from skat.engine.deal import SEATS
from skat.store.game_list import seat_fields_from, seats_columns_of
from skat.store.schema import metadata, one_of, series, unstored_steps
from skat.table.game_list import PassedInHand
from skat.table.records import OccupantKind

if TYPE_CHECKING:
    from sqlalchemy import Row
    from sqlalchemy.engine import Connection


def _seat_columns(seat: int) -> tuple[Column[Any], ...]:
    """The account, name and kind of one seat; the name may be cleared, so it alone may be null."""
    return (
        Column(f"seat_{seat}_account", Text, nullable=False),
        Column(f"seat_{seat}_name", Text),
        Column(f"seat_{seat}_kind", Text, nullable=False),
    )


passed_in_hands = Table(
    "passed_in_hands",
    metadata,
    Column("table_id", Text, primary_key=True),
    Column("series_number", SmallInteger, primary_key=True),
    Column("ordinal", SmallInteger, primary_key=True),
    Column("after_game", SmallInteger, nullable=False),
    *(column for seat in SEATS for column in _seat_columns(seat)),
    # The series of an ended table without a game is deleted by releases that know nothing of this table.
    ForeignKeyConstraint(["table_id", "series_number"], [series.c.table_id, series.c.number], ondelete="CASCADE"),
    CheckConstraint("series_number >= 1", name="passed_in_hands_series_number_counts_from_one"),
    CheckConstraint("ordinal >= 1", name="passed_in_hands_ordinal_counts_from_one"),
    CheckConstraint("after_game >= 0", name="passed_in_hands_after_game_is_not_negative"),
    *(
        one_of(
            f"seat_{seat}_kind", (kind.value for kind in OccupantKind), f"passed_in_hands_seat_{seat}_kind_is_a_kind"
        )
        for seat in SEATS
    ),
)


def passed_in_hand_from(row: Row[Any]) -> PassedInHand:
    """The hand a stored row holds."""
    return PassedInHand(**seat_fields_from(row, OccupantKind), after_game=row.after_game)


def read_passed_in_hands(connection: Connection, table_id: str, series_number: int) -> tuple[PassedInHand, ...]:
    """The passed-in hands of the table's series, in the order they were passed."""
    rows = connection.execute(
        select(passed_in_hands)
        .where(passed_in_hands.c.table_id == table_id, passed_in_hands.c.series_number == series_number)
        .order_by(passed_in_hands.c.ordinal)
    )
    return tuple(passed_in_hand_from(row) for row in rows)


def series_with_passed_in_hands_above(connection: Connection, table_id: str, series_number: int) -> tuple[int, ...]:
    """The table's series after `series_number` that hold passed-in hands, the latest first."""
    query = (
        select(passed_in_hands.c.series_number)
        .where(passed_in_hands.c.table_id == table_id, passed_in_hands.c.series_number > series_number)
        .distinct()
        .order_by(passed_in_hands.c.series_number.desc())
    )
    return tuple(connection.execute(query).scalars())


def append_passed_in_hands(
    connection: Connection, table_id: str, series_number: int, hands: tuple[PassedInHand, ...]
) -> None:
    """Store the hands the series does not hold yet; hands that do not continue the stored ones raise."""
    stored = read_passed_in_hands(connection, table_id, series_number)
    fresh = unstored_steps(table_id, stored, hands)
    for ordinal, hand in enumerate(fresh, start=len(stored) + 1):
        key = {"table_id": table_id, "series_number": series_number, "ordinal": ordinal}
        row = {**key, "after_game": hand.after_game, **seats_columns_of(hand)}
        connection.execute(insert(passed_in_hands).values(row))
