from typing import TYPE_CHECKING, Final

from sqlalchemy import CheckConstraint, Column, ForeignKeyConstraint, Integer, SmallInteger, Table, Text, delete, select
from sqlalchemy.dialects.postgresql import insert as upsert

from skat.engine.bidding import VALID_BIDS
from skat.store.schema import chairs, held_back, metadata, one_of
from skat.table.records import AuctionPlan, BidLimit, JumpTo, PassAhead, PlanMode, SeatPlan

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

    from skat.table.records import TableRecord

LIMIT_KIND: Final = "limit"
PASS_KIND: Final = "pass"  # noqa: S105 - the word for dropping out of the auction and no password
JUMP_KIND: Final = "jump"

# A seat's private plan for the auction, with the account that made it: it is read only while that account still sits
# in the chair, and it goes with the chair.
auction_plans = Table(
    "auction_plans",
    metadata,
    Column("table_id", Text, primary_key=True),
    Column("seat", Integer, primary_key=True),
    Column("account_id", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("value", SmallInteger),
    Column("mode", Text),
    ForeignKeyConstraint(["table_id", "seat"], [chairs.c.table_id, chairs.c.seat], ondelete="CASCADE"),
    one_of("kind", (LIMIT_KIND, PASS_KIND, JUMP_KIND), "auction_plans_kind_is_a_kind"),
    held_back("kind", [JUMP_KIND]),
    one_of("mode", (mode.value for mode in PlanMode), "auction_plans_mode_is_a_mode"),
    CheckConstraint(
        f"(kind = '{LIMIT_KIND}') = (value IS NOT NULL AND mode IS NOT NULL)",
        name="auction_plans_a_limit_has_a_value_and_a_mode",
    ),
    CheckConstraint(
        f"(kind = '{PASS_KIND}') = (value IS NULL AND mode IS NULL)",
        name="auction_plans_a_pass_has_no_value_and_no_mode",
    ),
    CheckConstraint(f"value IN ({', '.join(map(str, VALID_BIDS))})", name="auction_plans_value_is_a_bid"),
)


def _plan_of(kind: str, value: int | None, mode: str | None) -> AuctionPlan:
    """The plan a row holds; a row that fits no kind is corrupt and raises."""
    if kind == PASS_KIND and value is None and mode is None:
        return PassAhead()
    if kind == JUMP_KIND and value is not None and mode is None:
        return JumpTo(value)
    if kind == LIMIT_KIND and value is not None and mode is not None:
        return BidLimit(value, PlanMode(mode))
    message = f"impossible auction plan row: kind {kind!r}, value {value!r}, mode {mode!r}"
    raise ValueError(message)


def _columns_of(plan: AuctionPlan) -> dict[str, str | int | None]:
    if isinstance(plan, PassAhead):
        return {"kind": PASS_KIND, "value": None, "mode": None}
    if isinstance(plan, JumpTo):
        return {"kind": JUMP_KIND, "value": plan.value, "mode": None}
    return {"kind": LIMIT_KIND, "value": plan.value, "mode": plan.mode.value}


def read_plans(connection: Connection, table_id: str) -> frozenset[SeatPlan]:
    """The plans of the seats whose account still sits in the chair."""
    rows = connection.execute(
        select(auction_plans.c.seat, auction_plans.c.kind, auction_plans.c.value, auction_plans.c.mode)
        .join(
            chairs,
            (chairs.c.table_id == auction_plans.c.table_id)
            & (chairs.c.seat == auction_plans.c.seat)
            & (chairs.c.account_id == auction_plans.c.account_id),
        )
        .where(auction_plans.c.table_id == table_id)
    )
    return frozenset(SeatPlan(row.seat, _plan_of(row.kind, row.value, row.mode)) for row in rows)


def write_plans(connection: Connection, table: TableRecord) -> None:
    """Make the stored plans the record's: a seat without a plan loses its row."""
    wanted = {each.seat: each.plan for each in table.progress.plans}
    connection.execute(
        delete(auction_plans).where(
            auction_plans.c.table_id == table.id.value, auction_plans.c.seat.not_in(list(wanted))
        )
    )
    for seat, plan in wanted.items():
        occupant = table.chairs[seat - 1].occupant
        row = {
            "table_id": table.id.value,
            "seat": seat,
            "account_id": None if occupant is None else occupant.account_id,
            **_columns_of(plan),
        }
        insertion = upsert(auction_plans).values(row)
        connection.execute(
            insertion.on_conflict_do_update(
                index_elements=[auction_plans.c.table_id, auction_plans.c.seat],
                set_={column: insertion.excluded[column] for column in ("account_id", "kind", "value", "mode")},
            )
        )
