from typing import TYPE_CHECKING, Annotated, Final

from pydantic import Field

from skat.table.ready import (
    CONTINUE_AFTER_RESULTS,
    MARK_READY,
    NEW_SERIES,
    NEXT_SETTINGS,
    STOP_CONTINUING,
    ContinuesCommand,
    NewSeriesCommand,
    NextSettingsCommand,
    ReadyCommand,
)
from skat.table.series_end import END_ANSWER_SECONDS
from skat.web.command_routes import command_route, command_router
from skat.web.mcp import (
    CHANGE_NEXT_SERIES_SETTINGS_MARK,
    CONTINUE_AFTER_EVERY_RESULT_MARK,
    CONTINUE_AFTER_RESULT_MARK,
    START_NEW_SERIES_MARK,
    Exclusion,
    excluded,
)
from skat.web.table_options import OptionsRequest, SeriesLengthRequest, table_options_of
from skat.web.tables import CommandRequest, TableIdInPath

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence
    from skat.web.tables import TableAnswer

# „Weiter“ after a result: `TABLES_PATH/{table_id}` plus this.
TABLE_READY_SUFFIX: Final = "/ready"
# A member's standing word to continue after each result: `TABLES_PATH/{table_id}` plus this.
TABLE_CONTINUES_SUFFIX: Final = "/continues"
# The word taking it back: `TABLES_PATH/{table_id}` plus this.
TABLE_STOP_CONTINUING_SUFFIX: Final = "/stop-continuing"
# „Neue Serie“ after a series' end: `TABLES_PATH/{table_id}` plus this.
TABLE_NEW_SERIES_SUFFIX: Final = "/new-series"
# The next series' settings after a series' end: `TABLES_PATH/{table_id}` plus this.
TABLE_NEXT_SETTINGS_SUFFIX: Final = "/next-settings"


class SeriesRequest(CommandRequest):
    """A client names the series it saw by its number: its chair comes from the session."""

    series: Annotated[int, Field(strict=True, ge=1)]


class NewSeriesRequest(SeriesRequest):
    """„Neue Serie“ names the revision of the next series' settings it answers, `series.next_settings.revision`; left
    out, as a page of the release before sends it, it answers the settings the last series carried over, revision 0, so
    it is refused once a seat saved others.
    """

    settings: Annotated[int, Field(strict=True, ge=0)] = 0


class NextSettingsRequest(SeriesRequest):
    """The next series' length and rule options as the sheet that opens a table names them; left out, `options` are the
    official rules. `settings` is the revision of the next series' settings the sheet started from,
    `series.next_settings.revision`; left out it is revision 0, so the save is refused once a seat saved others.
    """

    settings: Annotated[int, Field(strict=True, ge=0)] = 0
    series_length: SeriesLengthRequest
    options: OptionsRequest | None = None


class ReadyRequest(SeriesRequest):
    """„Weiter“ names the result it saw too, by its number in the table's list."""

    ordinal: Annotated[int, Field(strict=True, ge=1)]


async def deal_next(presence: Presence, answer: TableAnswer) -> None:
    """Ask for the table's next deal."""
    # A replay asks again, so a deal lost after the first commit follows the retry.
    await presence.deal_now(answer.id)


async def deal_next_and_watch(presence: Presence, answer: TableAnswer) -> None:
    """Ask for the table's next deal, then watch the minute a new series waits for its answers."""
    await deal_next(presence, answer)
    # Another timer for the same minute finds it not over yet, or the series dealt.
    if answer.series is not None and answer.series.new_series_answer_by:
        presence.end_answer_watch.watch(answer.id, END_ANSWER_SECONDS)


@command_route(TABLE_READY_SUFFIX, MARK_READY, CONTINUE_AFTER_RESULT_MARK, then=deal_next)
def tap_weiter(table_id: TableIdInPath, body: ReadyRequest) -> ReadyCommand:
    """Say „Weiter“ after a result: your chair is ready for the next hand. Send the ask's `series` and `ordinal`;
    after the series' end use start_new_series or stop_playing.
    """
    return ReadyCommand(command_id=body.command_id, table_id=table_id, ordinal=body.ordinal, series=body.series)


@command_route(TABLE_CONTINUES_SUFFIX, CONTINUE_AFTER_RESULTS, CONTINUE_AFTER_EVERY_RESULT_MARK, then=deal_next)
def continue_after_every_result(table_id: TableIdInPath, body: CommandRequest) -> ContinuesCommand:
    """Say once that your chair continues after every result, so you are not asked for it again. An agent's word stays
    through series until it stands up or is sent away, a person's ends with the series; a series' end and a proposal
    to end it still wait for you.
    """
    return ContinuesCommand(command_id=body.command_id, table_id=table_id)


@command_route(TABLE_STOP_CONTINUING_SUFFIX, STOP_CONTINUING, excluded(Exclusion.PERSON_SWITCH), then=None)
def stop_continuing_after_every_result(table_id: TableIdInPath, body: CommandRequest) -> ContinuesCommand:
    """Take back the word to continue after every result: your chair is asked for „Weiter“ again, and a „Weiter“ it
    already gave for a result that stands goes with the word.
    """
    return ContinuesCommand(command_id=body.command_id, table_id=table_id)


@command_route(TABLE_NEXT_SETTINGS_SUFFIX, NEXT_SETTINGS, CHANGE_NEXT_SERIES_SETTINGS_MARK)
def change_next_series_settings(table_id: TableIdInPath, body: NextSettingsRequest) -> NextSettingsCommand:
    """Change what the next series is played with, after a series has ended: `series_length` games (a multiple of
    three, 3 to 99) and rule `options` as open_table names them, the official rules when left out. Send the ask's
    `series` and `settings`. A save takes back every seat's „Neue Serie“: tap again with start_new_series.
    """
    return NextSettingsCommand(
        command_id=body.command_id,
        table_id=table_id,
        series=body.series,
        settings=body.settings,
        length=body.series_length,
        options=table_options_of(body.options),
    )


@command_route(TABLE_NEW_SERIES_SUFFIX, NEW_SERIES, START_NEW_SERIES_MARK, then=deal_next_and_watch)
def start_new_series(table_id: TableIdInPath, body: NewSeriesRequest) -> NewSeriesCommand:
    """Say „Neue Serie“ after a series has ended: your chair is ready for the next series. Send the ask's `series`
    and `settings`. The first tap starts a minute: a seat that has not tapped by then counts as no and the table
    ends, so tap in time or call stop_playing.
    """
    return NewSeriesCommand(command_id=body.command_id, table_id=table_id, series=body.series, settings=body.settings)


def create_ready_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(
        tables,
        presence,
        reactions,
        tap_weiter,
        continue_after_every_result,
        stop_continuing_after_every_result,
        start_new_series,
        change_next_series_settings,
    )
