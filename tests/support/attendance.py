from typing import TYPE_CHECKING

from skat.table.rules import Attendance

if TYPE_CHECKING:
    from collections.abc import Iterable


def streaming(accounts: Iterable[str] | None = ()) -> Attendance | None:
    """The attendance of a table where exactly `accounts` hold an open stream and no agent lease runs; None, as the
    presence yields it, when `accounts` is None because it cannot tell.
    """
    return None if accounts is None else Attendance(frozenset(accounts), frozenset())
