from typing import TYPE_CHECKING, Final

from skat.engine.kontra import Word  # noqa: TC001 - pydantic reads the field type at runtime
from skat.table.kontra import SAY_KONTRA, KontraCommand
from skat.web.command_routes import command_route, command_router
from skat.web.mcp import SAY_KONTRA_MARK, SAY_NO_WORD_MARK
from skat.web.tables import CommandRequest, TableIdInPath, TableVersion

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A word said on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_KONTRA_SUFFIX: Final = "/kontra"
# The answer that a seat says no word now: `TABLES_PATH/{table_id}` plus this.
TABLE_NO_WORD_SUFFIX: Final = TABLE_KONTRA_SUFFIX + "/no-word"


class KontraRequest(CommandRequest):
    """A client names the word and the version it saw: its seat and position come from the session."""

    version: TableVersion
    word: Word


class NoWordRequest(CommandRequest):
    """A client names the version it saw: its seat and position come from the session."""

    version: TableVersion


@command_route(TABLE_KONTRA_SUFFIX, SAY_KONTRA, SAY_KONTRA_MARK)
def say_kontra(table_id: TableIdInPath, body: KontraRequest) -> KontraCommand:
    """Say Kontra, Re, Supra or Hirsch at a table that plays Kontra; each word doubles the list score once more.
    Send the `word` your ask names.
    """
    return KontraCommand(command_id=body.command_id, table_id=table_id, version=body.version, word=body.word)


@command_route(TABLE_NO_WORD_SUFFIX, SAY_KONTRA, SAY_NO_WORD_MARK)
def say_no_word(table_id: TableIdInPath, body: NoWordRequest) -> KontraCommand:
    """Answer the word your ask names with no word now, so that the table stops asking for it. The word stays open
    until you play your next card, unless the table's Kontra deadline is the first card: then it is given up.
    """
    return KontraCommand(command_id=body.command_id, table_id=table_id, version=body.version, word=None)


def create_kontra_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(tables, presence, reactions, say_kontra, say_no_word)
