"""The one log line of a table command: `table_command.ended` with the command, the table's id and how it ended."""

import logging
from enum import StrEnum
from typing import TYPE_CHECKING

from logline import StepTimer

from skat.table.awaiting import turn_seat_of
from skat.table.records import Actor, TableId, TableRecord
from skat.table.rules import seat_of

if TYPE_CHECKING:
    from skat.table.views import CommandResult, HandView

_LOGGER = logging.getLogger(__name__)


class CommandNotRun(StrEnum):
    """Why a table command did not run, beside the refusals of `skat.table.records`."""

    NO_TABLE = "no-table"


def command_step(command: str, table_id: str | None = None) -> StepTimer:
    """The timer of a table command's line; the id is logged only when it names a table, as parsed."""
    identifier = None if table_id is None else TableId.parse(table_id)
    return StepTimer(
        "table_command.ended", _LOGGER, command=command, table_id=None if identifier is None else identifier.value
    )


def refusal_facts(
    step: StepTimer, table: TableRecord, actor: Actor, sent_version: int | None, hand: HandView | None
) -> None:
    """Adds to the step the numbers that tell a refusal's causes apart: the actor's seat, None for a stranger, the
    version the command sent, None for a command that sends none, the table's version and whether the actor's seat is
    on turn in the actor's view of the hand at that version.
    """
    chair = seat_of(table, actor.account_id)
    seat = None if chair is None else chair.seat
    step.add(
        seat=seat,
        sent_version=sent_version,
        table_version=table.version,
        on_turn=seat is not None and seat == turn_seat_of(hand),
    )


def noted(step: StepTimer, result: CommandResult | None) -> CommandResult | None:
    """Ends the step refused when the command found no table or its result carries a refusal; passes the result on."""
    if result is None:
        step.refuse(CommandNotRun.NO_TABLE)
    elif result.refusal is not None:
        step.refuse(result.refusal.value)
    return result
