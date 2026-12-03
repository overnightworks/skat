"""What the presence works through: the stored chair holds and the agents' leases, the commands it gives the table
layer for the next deal and for a table nobody is at, and the sweeps of stored deadlines it runs on every pod.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterable
    from contextlib import AbstractContextManager

    from agents.mcp_server.place_store import LeaseRecord

    from skat.table.rules import Attendance
    from skat.web.presence_line import PresenceTimer
    from skat.web.presence_scheduler import Scheduler


@dataclass(frozen=True)
class ChairHold:
    """The presence's clock and timers, and the stored chair holds; each call raises when the store fails.

    `leave(table_id, account_id)` stores the account's hold as due one hold from now, the newest leave on any pod
    winning, and stores nothing for an account without a chair at the live table. `lapse(table_id, account_id)` stores
    it the same way only where the account has no hold at the table. `clear(table_id, account_id)` drops
    it, and waits for a freeing of it in flight. `due()` answers the (table id, account id) of the holds due now, a
    candidate list. `free_chair(table_id, account_id, absent)` frees the chair of a due hold and drops the hold, once:
    it enters `absent` in its worker once it holds the table and the hold, leaves it after the commit, and answers
    whether it freed the chair. `absent` yields None once the presence has stopped, which keeps the hold.
    """

    clock: Callable[[], float]
    scheduler: Scheduler
    leave: Callable[[str, str], Awaitable[None]]
    lapse: Callable[[str, str], Awaitable[None]]
    clear: Callable[[str, str], Awaitable[None]]
    due: Callable[[], Awaitable[Iterable[tuple[str, str]]]]
    free_chair: Callable[[str, str, AbstractContextManager[bool | None]], Awaitable[bool]]


@dataclass(frozen=True)
class AgentLeases:
    """Where an agent's lease lives and where the agent sits: `record` keeps the leases in the store every pod shares,
    `issuer` is the issuer of the agents' accounts, and `seated_tables(account_id)` answers the ids of the tables the
    account holds a chair at and raises when the store fails; the presence reads it only when a lease starts or lapses.
    """

    record: LeaseRecord
    issuer: str
    seated_tables: Callable[[str], Awaitable[Iterable[str]]]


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
class AskPulse:
    """The pulses that ask an awaited agent again; each call raises when the store fails.

    `due` answers the tables whose next ask's pulse is due on the service's clock, a candidate list. `pulse` settles
    one under the table's row lock, which moves its claim to the next ask, and tells the agents it is due for itself;
    it answers False, since a pulse changes no table a stream shows.
    """

    due: Callable[[], Awaitable[Iterable[str]]]
    pulse: Callable[[str], Awaitable[bool]]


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


@dataclass(frozen=True)
class Sweep:
    """One kind of stored deadline every pod sweeps: `due` reads the subjects (a table id first) that are due and
    `step` decides one under the table's row lock, answering whether it changed the table, which `changed` tells.
    """

    sweep_timer: PresenceTimer
    step_timer: PresenceTimer
    due: Callable[[], Awaitable[Iterable[tuple[str, ...]]]]
    step: Callable[[tuple[str, ...]], Awaitable[bool]]
    changed: Callable[[str], None]


async def table_subjects(due: Callable[[], Awaitable[Iterable[str]]]) -> list[tuple[str, ...]]:
    return [(table_id,) for table_id in await due()]
