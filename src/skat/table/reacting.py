"""A person at the table throws a reaction that every page at the table shows and plays: who may throw, how often, and
for how long.

A reaction changes nothing stored and moves no table version. `Reaction` is the emotes of the tray; the objects a tap
sets off are the ones the page build's looks announce, which the adapter admits beside them. Anyone who sits at the
table or watches it may throw; each person may throw `REACTIONS_PER_WINDOW` within any `REACTION_WINDOW_SECONDS`, over
all tables together. A table's answers show the throws made within `REACTION_SHOWN_SECONDS`, keeping at most
`REACTION_SHOWN_AT_MOST`.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol

if TYPE_CHECKING:
    from skat.table.views import TableView

__all__ = [
    "REACTIONS_PER_WINDOW",
    "REACTION_SHOWN_AT_MOST",
    "REACTION_SHOWN_SECONDS",
    "REACTION_WINDOW_SECONDS",
    "Reaction",
    "ReactionLog",
    "ReactionRefusal",
    "Thrown",
    "may_throw",
    "throwing_seat",
]

REACTIONS_PER_WINDOW: Final = 6
"""How many reactions one person may throw within `REACTION_WINDOW_SECONDS`."""

REACTION_WINDOW_SECONDS: Final = 10.0

REACTION_SHOWN_SECONDS: Final = 4.0
"""How long a reaction stays in the answers of its table: long enough for every stream to read it after its wake."""

REACTION_SHOWN_AT_MOST: Final = 12
"""How many reactions of one table are kept; a flood of several people shows the latest ones."""


class Reaction(StrEnum):
    """The emotes a person may throw at the table; the value is the token clients read and send."""

    CLAP = "clap"
    LAUGH = "laugh"
    GASP = "gasp"
    FIRE = "fire"
    CHEERS = "cheers"
    KNOCK = "knock"


class ReactionRefusal(StrEnum):
    """Why a reaction was refused; the value is the token clients read."""

    NOT_AT_THE_TABLE = "not-at-the-table"
    TOO_FAST = "too-fast"


@dataclass(frozen=True)
class Thrown:
    """One reaction: its number at the table, the id of what was thrown, and who threw it; a watcher is no seat and has
    no name."""

    number: int
    reaction: str
    by_seat: int | None


class ReactionLog(Protocol):  # pragma: no cover - a port's method bodies are signatures
    """What each table's streams show of the reactions, and the throws each person made lately."""

    async def throw(self, table_id: str, account_id: str, reaction: str, by_seat: int | None) -> int | None:
        """Record a throw when `account_id` is within `REACTIONS_PER_WINDOW` over `REACTION_WINDOW_SECONDS`, and return
        its number at the table; return None when the account is over the limit.
        """
        ...

    async def shown(self, table_id: str) -> tuple[Thrown, ...]:
        """The table's reactions that are still shown, the oldest first."""
        ...


def throwing_seat(view: TableView) -> int | None:
    """The viewer's own seat, None for a watcher."""
    return next((chair.seat for chair in view.chairs if chair.is_mine), None)


def may_throw(view: TableView, *, watching: bool) -> bool:
    """Whether the viewer of `view` may throw a reaction at this table: seated or watching, and the table has not
    ended.
    """
    return view.ended is None and (watching or throwing_seat(view) is not None)
