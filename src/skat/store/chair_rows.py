from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update

from skat.store.schema import chairs
from skat.store.series import mark_revision_of, mark_stands
from skat.table.records import Chair, Nudges, Occupant, OccupantKind, TurnStatement

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy import Row
    from sqlalchemy.engine import Connection

    from skat.table.records import TableRecord


def chair_of(seat: Row[*tuple[Any, ...]], revision: int | None) -> Chair:
    occupant = (
        None
        if seat.account_id is None
        else Occupant(
            seat.account_id,
            seat.display_name,
            OccupantKind(seat.occupant_kind),
            seat.owner_account,
            _keep_days_of(seat),
        )
    )
    ready = mark_stands(seat.ready, seat.ready_settings, revision)
    return Chair(
        seat.seat,
        occupant,
        ready=ready,
        turn_state=_turn_state_of(seat),
        seated_at=seat.seated_at,
        continues=seat.continue_account is not None and seat.continue_account == seat.account_id,
        nudges=_nudges_of(seat),
    )


def _nudges_of(seat: Row[*tuple[Any, ...]]) -> Nudges | None:
    """The chair's nudges, None unless all three columns are set; whether they belong to the table's version is the
    view's to judge.
    """
    if seat.nudge_version is None or seat.nudge_seats is None or seat.nudged_at is None:
        return None
    return Nudges(seat.nudge_version, tuple(seat.nudge_seats), seat.nudged_at)


def nudge_values(nudges: Nudges) -> dict[str, Any]:
    """The columns of the chair's nudges."""
    return {"nudge_version": nudges.version, "nudge_seats": list(nudges.nudgers), "nudged_at": nudges.last_at}


def _keep_days_of(seat: Row[*tuple[Any, ...]]) -> int | None:
    """The keep period of the chair, read only while the account that named it still sits there."""
    return seat.keep_days if seat.keep_account == seat.account_id else None


def _turn_state_of(seat: Row[*tuple[Any, ...]]) -> TurnStatement | None:
    """The statement of the chair, read only while the account that stated it still sits there."""
    if seat.turn_state_account is None or seat.turn_state_account != seat.account_id:
        return None
    return TurnStatement(seat.turn_state_stopped, bool(seat.turn_state_thinking), seat.turn_state_at)


def turn_state_values(chair: Chair | None) -> dict[str, Any]:
    """The columns of the chair's statement; no chair, or one without a statement or an occupant, clears them."""
    statement = None if chair is None else chair.turn_state
    if chair is None or statement is None or chair.occupant is None:
        return {
            "turn_state_account": None,
            "turn_state_stopped": None,
            "turn_state_thinking": None,
            "turn_state_at": None,
        }
    return {
        "turn_state_account": chair.occupant.account_id,
        "turn_state_stopped": statement.stopped,
        "turn_state_thinking": statement.thinking,
        "turn_state_at": statement.stated_at,
    }


def keep_values(occupant: Occupant | None) -> dict[str, Any]:
    """The columns of the occupant's keep period; an occupant without one, or no occupant, clears them."""
    if occupant is None or occupant.keep_days is None:
        return {"keep_account": None, "keep_days": None}
    return {"keep_account": occupant.account_id, "keep_days": occupant.keep_days}


def read_seats(connection: Connection, table_id: str) -> Sequence[Row[*tuple[Any, ...]]]:
    return connection.execute(
        select(
            chairs.c.seat,
            chairs.c.account_id,
            chairs.c.display_name,
            chairs.c.occupant_kind,
            chairs.c.owner_account,
            chairs.c.seated_at,
            chairs.c.ready,
            chairs.c.ready_settings,
            chairs.c.held_in_hand,
            chairs.c.former_holder_name,
            chairs.c.turn_state_account,
            chairs.c.turn_state_stopped,
            chairs.c.turn_state_thinking,
            chairs.c.turn_state_at,
            chairs.c.continue_account,
            chairs.c.keep_account,
            chairs.c.keep_days,
            chairs.c.nudge_version,
            chairs.c.nudge_seats,
            chairs.c.nudged_at,
        )
        .where(chairs.c.table_id == table_id)
        .order_by(chairs.c.seat)
    ).all()


def write_chairs(connection: Connection, table: TableRecord) -> None:
    """Write each chair; the nudge columns are never named, so a save keeps the nudges."""
    revision = mark_revision_of(table.series)
    for chair in table.chairs:
        occupant = chair.occupant
        connection.execute(
            update(chairs)
            .where(chairs.c.table_id == table.id.value, chairs.c.seat == chair.seat)
            .values(
                account_id=None if occupant is None else occupant.account_id,
                display_name=None if occupant is None else occupant.display_name,
                occupant_kind=None if occupant is None else occupant.kind.value,
                owner_account=None if occupant is None else occupant.owner_account,
                seated_at=chair.seated_at,
                ready=chair.ready,
                ready_settings=revision if chair.ready else None,
                held_in_hand=sorted(mark.account_id for mark in table.progress.seats_held if mark.seat == chair.seat),
                former_holder_name=table.progress.former_holder_name(chair.seat),
                continue_account=occupant.account_id if chair.continues and occupant is not None else None,
                **keep_values(occupant),
                **turn_state_values(chair),
            )
        )
