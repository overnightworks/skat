import copy
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Final

from skat.table.game_list import result_view_of
from skat.table.records import (
    CommandKind,
    CreateTable,
    Decision,
    NextSettings,
    Refusal,
    TableOptions,
    clocked_command_kind,
    command_kind,
    table_payload,
)
from skat.table.rules import (
    create_payload,
    next_settings_of,
    result_pending,
    seat_of,
    series_number_of,
    series_over,
)
from skat.table.series_end import answer_left

if TYPE_CHECKING:
    from datetime import datetime

    from skat.table.records import Actor, Chair, TableRecord

READY_COMMAND: Final = "ready"
NEW_SERIES_COMMAND: Final = "new-series"
NEXT_SETTINGS_COMMAND: Final = "next-series-settings"
CONTINUES_COMMAND: Final = "continues"
STOP_CONTINUING_COMMAND: Final = "stop-continuing"


@dataclass(frozen=True)
class ReadyCommand:
    """„Weiter“ after a result; `ordinal` numbers the result the page saw and `series` the series it belongs to, and the
    chair comes from the session.
    """

    command_id: str
    table_id: str
    ordinal: int
    series: int


@dataclass(frozen=True)
class ContinuesCommand:
    """A seated member's standing word that its chair continues after each result, or the word taking it back; the chair
    comes from the session.
    """

    command_id: str
    table_id: str


def ready_payload(command: ReadyCommand) -> str:
    """The receipt's payload: a retry repeats its series and ordinal, so „Weiter“ for another result or series is
    another request.
    """
    return f"{command.table_id}:{command.series}:{command.ordinal}"


@dataclass(frozen=True)
class NewSeriesCommand:
    """„Neue Serie“ after a series' end; `series` numbers the series it ended, `settings` the revision of the next
    series' settings it answers, and the chair comes from the session.
    """

    command_id: str
    table_id: str
    series: int
    settings: int


def new_series_payload(command: NewSeriesCommand) -> str:
    """The receipt's payload: a retry repeats its series and settings, so „Neue Serie“ for another series or on other
    settings is another request.
    """
    return f"{command.table_id}:{command.series}:{command.settings}"


@dataclass(frozen=True)
class NextSettingsCommand:
    """Save the next series' settings after a series' end: the `length` and rule `options` the page's sheet holds,
    for the series that follows the one numbered `series`, started from the revision `settings` of the next series'
    settings the sheet saw; the chair comes from the session.
    """

    command_id: str
    table_id: str
    series: int
    settings: int
    length: int
    options: TableOptions


def next_settings_payload(command: NextSettingsCommand) -> str:
    """The receipt's payload: the table, the series and the settings as the opening of a table writes them, so a retry
    that carries other settings is another request and every pod writes the same text.
    """
    settings = create_payload(CreateTable(command.command_id, command.length, command.options))
    return f"{command.table_id}:{command.series}:{command.settings}:{settings}"


def decide_ready(table: TableRecord, actor: Actor, command: ReadyCommand) -> Decision:
    """„Weiter“ marks the actor's chair: no chair, no pending result, another series than the table's, another result
    than the pending one, then no game left in the series.

    A chair already ready stays as it is, with no new version, so a tap from a second tab is no error.
    """
    chair = seat_of(table, actor.account_id)
    if chair is None:
        return Decision(table, Refusal.NOT_SEATED)
    result = result_view_of(table)
    if result is None:
        return Decision(table, Refusal.NO_RESULT)
    if command.series != series_number_of(table):
        return Decision(table, Refusal.STALE_SERIES)
    if command.ordinal != result.ordinal:
        return Decision(table, Refusal.STALE_RESULT)
    if series_over(table):
        return Decision(table, Refusal.SERIES_OVER)
    return _marked(table, chair)


def decide_continues(table: TableRecord, actor: Actor) -> Decision:
    """The actor's chair continues after each result from now on: no chair, then the word stands until it is taken
    back or the chair changes hands, and a person's also until the next series is dealt. A result that is pending
    counts at once, as a sitter's does, unless the series is over.

    A chair that already continues stays as it is, with no new version.
    """
    chair = seat_of(table, actor.account_id)
    if chair is None or chair.occupant is None:
        return Decision(table, Refusal.NOT_SEATED)
    if chair.continues:
        return Decision(table)
    word_said = _with_chair(table, chair, continues=True)
    return Decision(ready_continuing(word_said) if result_pending(table) else word_said)


def decide_stop_continuing(table: TableRecord, actor: Actor) -> Decision:
    """The actor's chair no longer continues by itself: no chair, then the word is gone. While a result is pending
    and the series goes on, the chair's „Weiter“ goes with it, so the table waits for the actor's tap again.

    A chair that does not continue stays as it is, with no new version.
    """
    chair = seat_of(table, actor.account_id)
    if chair is None or chair.occupant is None:
        return Decision(table, Refusal.NOT_SEATED)
    if not chair.continues:
        return Decision(table)
    waits_for_tap = result_pending(table) and not series_over(table)
    return Decision(_with_chair(table, chair, continues=False, ready=chair.ready and not waits_for_tap))


def ready_continuing(table: TableRecord) -> TableRecord:
    """The table with every chair that continues marked ready, the one rule that makes the word a „Weiter“: at a hand's
    end and when the word is said at a pending result. At a series' end none is, since „Neue Serie“ is no word to give
    ahead. A standing end proposal does not undo it: the next deal waits for the proposal (`next_deal_due`), not for
    a chair's mark.
    """
    if series_over(table):
        return table
    chairs = tuple(replace(chair, ready=True) if chair.continues else chair for chair in table.chairs)
    return copy.replace(table, chairs=chairs)


def decide_new_series(table: TableRecord, actor: Actor, command: NewSeriesCommand, now: datetime) -> Decision:
    """„Neue Serie“ marks the actor's chair: no chair, no series, another series than the table's, a series not yet
    over, then settings other than the next series' current ones. The first mark starts the minute after which the
    seats that stayed silent count as no, and a mark that comes after it is refused, since those seats end the table.

    A chair already marked stays as it is, with no new version; the deal after the third mark starts the next series.
    """
    chair = seat_of(table, actor.account_id)
    if chair is None:
        return Decision(table, Refusal.NOT_SEATED)
    if table.series is None:
        return Decision(table, Refusal.NO_SERIES)
    if command.series != series_number_of(table):
        return Decision(table, Refusal.STALE_SERIES)
    if not series_over(table):
        return Decision(table, Refusal.SERIES_NOT_OVER)
    if command.settings != next_settings_of(table).revision:
        return Decision(table, Refusal.STALE_SETTINGS)
    if chair.ready:
        return Decision(table)
    asked_at = table.series.new_series_asked_at
    if asked_at is not None and answer_left(asked_at, now) <= timedelta(0):
        return Decision(table, Refusal.ANSWER_TIME_OVER)
    marked = _marked(table, chair).table
    return Decision(copy.replace(marked, series=replace(table.series, new_series_asked_at=asked_at or now)))


def decide_change_next_settings(
    table: TableRecord, actor: Actor, command: NextSettingsCommand, now: datetime
) -> Decision:
    """A seated member saves the settings the next series is dealt with: no chair, no series, another series than the
    table's, a series not yet over, settings saved since the sheet started from them, then a minute of „Neue Serie“
    that ran out, since the silent seats end the table.

    The save counts as the settings' next revision and takes back every seat's „Neue Serie“, the saver's too, since
    each was given on the settings before; with no mark standing no minute runs, so the first choice on the new
    settings starts a fresh one.
    """
    chair = seat_of(table, actor.account_id)
    if chair is None:
        return Decision(table, Refusal.NOT_SEATED)
    if table.series is None:
        return Decision(table, Refusal.NO_SERIES)
    if command.series != series_number_of(table):
        return Decision(table, Refusal.STALE_SERIES)
    if not series_over(table):
        return Decision(table, Refusal.SERIES_NOT_OVER)
    current = next_settings_of(table)
    if command.settings != current.revision:
        return Decision(table, Refusal.STALE_SETTINGS)
    asked_at = table.series.new_series_asked_at
    if asked_at is not None and answer_left(asked_at, now) <= timedelta(0):
        return Decision(table, Refusal.ANSWER_TIME_OVER)
    saved = NextSettings(command.length, command.options, current.revision + 1)
    series = replace(table.series, next_settings=saved, new_series_asked_at=None)
    chairs = tuple(replace(each, ready=False) for each in table.chairs)
    return Decision(copy.replace(table, version=table.version + 1, chairs=chairs, series=series))


MARK_READY: Final[CommandKind[ReadyCommand]] = command_kind(READY_COMMAND, ready_payload, decide_ready)
CONTINUE_AFTER_RESULTS: Final[CommandKind[ContinuesCommand]] = command_kind(
    CONTINUES_COMMAND, table_payload, lambda table, actor, _command: decide_continues(table, actor)
)
STOP_CONTINUING: Final[CommandKind[ContinuesCommand]] = command_kind(
    STOP_CONTINUING_COMMAND, table_payload, lambda table, actor, _command: decide_stop_continuing(table, actor)
)
NEW_SERIES: Final[CommandKind[NewSeriesCommand]] = clocked_command_kind(
    NEW_SERIES_COMMAND, new_series_payload, decide_new_series
)
NEXT_SETTINGS: Final[CommandKind[NextSettingsCommand]] = clocked_command_kind(
    NEXT_SETTINGS_COMMAND, next_settings_payload, decide_change_next_settings
)


def _marked(table: TableRecord, chair: Chair) -> Decision:
    if chair.ready:
        return Decision(table)
    chairs = tuple(replace(each, ready=True) if each.seat == chair.seat else each for each in table.chairs)
    return Decision(copy.replace(table, version=table.version + 1, chairs=chairs))


def _with_chair(table: TableRecord, chair: Chair, *, continues: bool, ready: bool | None = None) -> TableRecord:
    changed = replace(chair, continues=continues, ready=chair.ready if ready is None else ready)
    chairs = tuple(changed if each.seat == chair.seat else each for each in table.chairs)
    return copy.replace(table, version=table.version + 1, chairs=chairs)
