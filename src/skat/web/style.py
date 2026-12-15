from typing import TYPE_CHECKING, Annotated, Final

from skat.table.look_ids import StyleId
from skat.table.style import CHANGE_STYLE, StyleCommand
from skat.web.command_routes import command_route, command_router
from skat.web.look_manifests import admitting
from skat.web.mcp import Exclusion, excluded
from skat.web.tables import CommandRequest, TableIdInPath

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# The table's style: `TABLES_PATH/{table_id}` plus this.
TABLE_STYLE_SUFFIX: Final = "/style"


def create_style_router(
    tables: TableService, presence: Presence, reactions: ReactionLog, styles: Sequence[str]
) -> APIRouter:
    """The style route, admitting the `styles` the page build's looks announce."""

    class StyleRequest(CommandRequest):
        """A client names the style the whole table gets: its chair comes from the session."""

        style: Annotated[str, *admitting(styles, "style")]

    @command_route(TABLE_STYLE_SUFFIX, CHANGE_STYLE, excluded(Exclusion.TABLE_LOOK))
    def choose_style(table_id: TableIdInPath, body: StyleRequest) -> StyleCommand:
        """Give the table a style: it changes for everyone at the table, watchers included.

        Refused: not seated. The style the table already has changes nothing and is no error.
        """
        return StyleCommand(command_id=body.command_id, table_id=table_id, style=StyleId(body.style))

    return command_router(tables, presence, reactions, choose_style)
