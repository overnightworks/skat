from functools import partial
from typing import TYPE_CHECKING, Annotated, Final

from fastapi import APIRouter, Request, Response
from pydantic import Field

from skat.table.ready import ContinuesCommand, NewSeriesCommand, NextSettingsCommand, ReadyCommand
from skat.table.series_end import END_ANSWER_SECONDS
from skat.web.mcp import (
    CHANGE_NEXT_SERIES_SETTINGS_MARK,
    CONTINUE_AFTER_EVERY_RESULT_MARK,
    CONTINUE_AFTER_RESULT_MARK,
    START_NEW_SERIES_MARK,
)
from skat.web.table_options import OptionsRequest, SeriesLengthRequest, table_options_of
from skat.web.tables import (
    COMMAND_RESPONSES,
    TABLES_PATH,
    CommandRequest,
    TableAnswer,
    TableIdInPath,
    actor_of,
    command_answer,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from skat.table.records import Actor
    from skat.table.rules import Attendance
    from skat.table.service import TableService
    from skat.table.views import CommandResult
    from skat.web.presence import Presence

# „Weiter“ after a result: `TABLES_PATH/{table_id}` plus this.
TABLE_READY_SUFFIX: Final = "/ready"
# An agent's standing word to continue after each result: `TABLES_PATH/{table_id}` plus this.
TABLE_CONTINUES_SUFFIX: Final = "/continues"
# „Neue Serie“ after a series' end: `TABLES_PATH/{table_id}` plus this.
TABLE_NEW_SERIES_SUFFIX: Final = "/new-series"
# The next series' settings after a series' end: `TABLES_PATH/{table_id}` plus this.
TABLE_NEXT_SETTINGS_SUFFIX: Final = "/next-settings"


class SeriesRequest(CommandRequest):
    """A client names the series it saw by its number, `series.number` in the table's answer: its chair comes from the
    session.
    """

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

    def command_of(self, table_id: str) -> NextSettingsCommand:
        return NextSettingsCommand(
            command_id=self.command_id,
            table_id=table_id,
            series=self.series,
            settings=self.settings,
            length=self.series_length,
            options=table_options_of(self.options),
        )


class ReadyRequest(SeriesRequest):
    """„Weiter“ names the result it saw too, by its number in the table's list."""

    ordinal: Annotated[int, Field(strict=True, ge=1)]


async def _answer_and_deal[Command](
    run: Callable[[Actor, Command, Attendance], CommandResult | None],
    command: Command,
    request: Request,
    presence: Presence,
    table_id: str,
    response: Response,
) -> Response | TableAnswer:
    """`command_answer` for a command the request's session actor gives, then the ask for the table's next deal."""
    answer = await command_answer(partial(run, actor_of(request), command), presence, table_id, response)
    # A replay asks again, so a deal lost after the first commit follows the retry.
    if isinstance(answer, TableAnswer):
        await presence.deal_now(table_id)
    return answer


def create_ready_router(tables: TableService, presence: Presence) -> APIRouter:
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_READY_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=CONTINUE_AFTER_RESULT_MARK,
    )
    async def tap_weiter(
        table_id: TableIdInPath, body: ReadyRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say „Weiter“ after a result: your chair is ready for the next hand. Send the ask's `series` and `ordinal`;
        after the series' end use start_new_series or stop_playing.
        """
        command = ReadyCommand(command_id=body.command_id, table_id=table_id, ordinal=body.ordinal, series=body.series)
        return await _answer_and_deal(tables.mark_ready, command, request, presence, table_id, response)

    _add_continue_after_every_result(router, tables, presence)
    _add_start_new_series(router, tables, presence)
    _add_change_next_series_settings(router, tables, presence)
    return router


def _add_continue_after_every_result(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_CONTINUES_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=CONTINUE_AFTER_EVERY_RESULT_MARK,
    )
    async def continue_after_every_result(
        table_id: TableIdInPath, body: CommandRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say once that your chair continues after every result, so you are not asked for it again. It stays through
        hands and series until you stand up or are sent away; a series' end and a proposal to end it still wait for you.
        """
        command = ContinuesCommand(command_id=body.command_id, table_id=table_id)
        return await _answer_and_deal(tables.continue_after_results, command, request, presence, table_id, response)


def _add_change_next_series_settings(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_NEXT_SETTINGS_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=CHANGE_NEXT_SERIES_SETTINGS_MARK,
    )
    async def change_next_series_settings(
        table_id: TableIdInPath, body: NextSettingsRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Change what the next series is played with, after a series has ended: `series_length` games (a multiple of
        three, 3 to 99) and rule `options` as open_table names them, the official rules when left out. Send the ask's
        `series` and `settings`. A save takes back every seat's „Neue Serie“: tap again with start_new_series.
        """
        return await command_answer(
            partial(tables.change_next_settings, actor_of(request), body.command_of(table_id)),
            presence,
            table_id,
            response,
        )


def _add_start_new_series(router: APIRouter, tables: TableService, presence: Presence) -> None:
    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_NEW_SERIES_SUFFIX,
        response_model=TableAnswer,
        responses=COMMAND_RESPONSES,
        openapi_extra=START_NEW_SERIES_MARK,
    )
    async def start_new_series(
        table_id: TableIdInPath, body: NewSeriesRequest, request: Request, response: Response
    ) -> Response | TableAnswer:
        """Say „Neue Serie“ after a series has ended: your chair is ready for the next series. Send the ask's `series`
        and `settings`. The first tap starts a minute: a seat that has not tapped by then counts as no and the table
        ends, so tap in time or call stop_playing.
        """
        command = NewSeriesCommand(
            command_id=body.command_id, table_id=table_id, series=body.series, settings=body.settings
        )
        answer = await _answer_and_deal(tables.start_new_series, command, request, presence, table_id, response)
        # Another timer for the same minute finds it not over yet, or the series dealt.
        if isinstance(answer, TableAnswer) and answer.series is not None and answer.series.new_series_answer_by:
            presence.end_answer_watch.watch(table_id, END_ANSWER_SECONDS)
        return answer
