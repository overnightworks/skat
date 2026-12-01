"""The commands the presence gives the table layer for the next deal and for a table nobody is at."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterable
    from contextlib import AbstractContextManager

    from skat.table.rules import Attendance


@dataclass(frozen=True)
class NextDeal:
    """The next deal's commands and its stored pause; each call raises when the store fails.

    `deal` deals at once and `after_pause` deals a table whose pause is over, dropping the pause once; both answer
    whether they dealt, and enter `connected_accounts` in their worker once they hold the table (`after_pause` calls
    it with those seated there). It yields who is connected then, and None once the presence has stopped; either
    that or a `PresenceUnknownError` deals nothing and keeps the pause. `pause` stores a pause where there is none,
    `defer` stores it as due now and `due` answers the tables whose pause is over.
    """

    deal: Callable[[str, AbstractContextManager[Attendance | None]], Awaitable[bool]]
    after_pause: Callable[[str, Callable[[frozenset[str]], AbstractContextManager[Attendance | None]]], Awaitable[bool]]
    pause: Callable[[str], Awaitable[None]]
    defer: Callable[[str], Awaitable[None]]
    due: Callable[[], Awaitable[Iterable[str]]]


@dataclass(frozen=True)
class EmptyTable:
    """The commands that end a table nobody is connected to and that note who is there; each call raises when the
    store fails.

    `end` settles a table whose wait looked up and `note` stores since when nobody has been at a table, wherever who
    is connected changes; both answer whether the table ended and enter `connected_accounts` in their worker once
    they hold the table, which yields who is connected then, and None once the presence has stopped. `due` answers
    the tables whose wait is up on the store's clock and `unstamped` the live undealt tables with no wait started.
    """

    end: Callable[[str, AbstractContextManager[Attendance | None]], Awaitable[bool]]
    note: Callable[[str, AbstractContextManager[Attendance | None]], Awaitable[bool]]
    due: Callable[[], Awaitable[Iterable[str]]]
    unstamped: Callable[[], Awaitable[Iterable[str]]]
