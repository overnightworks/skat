"""Whether a seated account may give up, shorten, play open, abort the hand, end the series or stop, each asked of the
decision that owns its rule.
"""

from enum import StrEnum
from typing import TYPE_CHECKING, Final

from skat.engine.declaration import Announcement
from skat.engine.narrowing import present
from skat.table.hand_abort import AGREE_TO_ABORT_COMMAND, decide_agree_to_abort
from skat.table.playing import (
    GiveUpCommand,
    ShortenCommand,
    decide_give_up,
    decide_shorten,
    who_may_play_open,
)
from skat.table.records import Actor
from skat.table.rules import GIVE_UP_COMMAND, PLAY_OPEN_COMMAND, SHORTEN_COMMAND, seat_of
from skat.table.series_end import (
    AGREE_TO_END_SERIES_COMMAND,
    STOP_PLAYING_COMMAND,
    decide_stop_playing,
    seat_agreeing_to_end,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from skat.table.records import Decision, TableRecord


class OfferedCommand(StrEnum):
    """A command's name as the table offers it to a seated account."""

    GIVE_UP = GIVE_UP_COMMAND
    SHORTEN = SHORTEN_COMMAND
    PLAY_OPEN = PLAY_OPEN_COMMAND
    AGREE_TO_ABORT_HAND = AGREE_TO_ABORT_COMMAND
    AGREE_TO_END_SERIES = AGREE_TO_END_SERIES_COMMAND
    STOP_PLAYING = STOP_PLAYING_COMMAND


def offered_commands(table: TableRecord, account_id: str) -> tuple[OfferedCommand, ...]:
    """The commands, in the enum's order, whose own decision would change the table if the account sent them now; an
    abort and an end of the series only as the first yes, since a standing vote or proposal is answered where it is
    asked. An account without a chair is offered none.

    Each offer rests on facts every viewer may know: a play open is offered without the search that decides it.
    """
    chair = seat_of(table, account_id)
    if chair is None:
        return ()
    actor = Actor(account_id=account_id, display_name=present(chair.occupant).display_name)
    return tuple(command for command in OfferedCommand if _OFFERED[command](table, actor))


def _changes(table: TableRecord, decision: Decision) -> bool:
    return decision.table.version > table.version


def _give_up_offered(table: TableRecord, actor: Actor) -> bool:
    return _changes(table, decide_give_up(table, actor, GiveUpCommand("", table.id.value, table.version)))


def _shorten_offered(table: TableRecord, actor: Actor) -> bool:
    command = ShortenCommand("", table.id.value, table.version, Announcement.NONE)
    return _changes(table, decide_shorten(table, actor, command))


def _play_open_offered(table: TableRecord, actor: Actor) -> bool:
    return isinstance(who_may_play_open(table, actor, table.version), tuple)


def _abort_offered(table: TableRecord, actor: Actor) -> bool:
    return not table.progress.abort_yes and _changes(table, decide_agree_to_abort(table, actor))


def _series_end_offered(table: TableRecord, actor: Actor) -> bool:
    proposer = seat_agreeing_to_end(table, actor)
    return isinstance(proposer, tuple) and proposer[1].end_proposal is None


def _stop_offered(table: TableRecord, actor: Actor) -> bool:
    return decide_stop_playing(table, actor) is None


_OFFERED: Final[Mapping[OfferedCommand, Callable[[TableRecord, Actor], bool]]] = {
    OfferedCommand.GIVE_UP: _give_up_offered,
    OfferedCommand.SHORTEN: _shorten_offered,
    OfferedCommand.PLAY_OPEN: _play_open_offered,
    OfferedCommand.AGREE_TO_ABORT_HAND: _abort_offered,
    OfferedCommand.AGREE_TO_END_SERIES: _series_end_offered,
    OfferedCommand.STOP_PLAYING: _stop_offered,
}
