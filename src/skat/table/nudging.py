"""A seated player's nudge asks a seat the table waits for once more: who may nudge which seat when, and the state of
each chair that each viewer is shown.

A nudge moves no table version and stores no receipt: the chair keeps the nudges made at the table's version
(`skat.table.records.Nudges`), which the table's view carries, and `skat.table.nudge_seat` decides one under the
table's row lock. Time is judged here on the clock the caller passes: the table's wait counts from the time its version
last changed. At most `NUDGES_PER_VERSION` nudges a seat per version, the first once the table has waited
`ASK_AGAIN_AFTER` and each next that long after the one before it.
"""

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from skat.table.asking import ASK_AGAIN_AFTER
from skat.table.awaiting import awaited_seats

if TYPE_CHECKING:
    from datetime import datetime

    from skat.table.records import Nudges
    from skat.table.views import ChairView, TableView

__all__ = [
    "NUDGES_PER_VERSION",
    "NudgeRefusal",
    "NudgeRequest",
    "NudgeState",
    "is_retry",
    "nudge_refusal",
    "nudge_states",
    "own_nudges",
]

NUDGES_PER_VERSION: Final = 2
"""How many times at most a seat the table waits for is nudged at one version."""


class NudgeRefusal(StrEnum):
    """Why a nudge was refused; the value is the token clients read."""

    NOT_SEATED = "not-seated"
    STALE_VERSION = "stale-version"
    SEAT_OPEN = "seat-open"
    NOT_WAITING = "not-waiting"
    OWN_SEAT = "own-seat"
    AWAY = "away"
    TOO_EARLY = "too-early"
    ALREADY_NUDGED = "already-nudged"


@dataclass(frozen=True)
class NudgeRequest:
    """What a nudger sends: the version it read, the seat it nudges and how many nudges that seat had when it read."""

    version: int
    seat: int
    nudges: int


@dataclass(frozen=True)
class NudgeState:
    """A chair's nudges for one viewer: how many, whether the viewer may nudge it now (the cap not reached; whether the
    minute has passed is not part of it) and the latest nudger's seat, only for the nudged seat's own viewer.
    """

    nudges: int
    may_nudge: bool
    by_seat: int | None


def _own_chair(view: TableView) -> ChairView | None:
    return next((chair for chair in view.chairs if chair.is_mine), None)


def _count_of(made: Nudges | None) -> int:
    return 0 if made is None else made.count


def _nudges_of_seat(view: TableView, seat: int) -> Nudges | None:
    return next((chair.nudges for chair in view.chairs if chair.seat == seat), None)


def _refusal_of_the_seat(view: TableView, request: NudgeRequest) -> NudgeRefusal | None:
    own = _own_chair(view)
    if own is None:
        return NudgeRefusal.NOT_SEATED
    if request.version != view.version:
        return NudgeRefusal.STALE_VERSION
    if request.seat == own.seat:
        return NudgeRefusal.OWN_SEAT
    if view.hand is not None and view.hand.waiting_seat is not None:
        return NudgeRefusal.SEAT_OPEN
    if request.seat not in awaited_seats(view):
        return NudgeRefusal.NOT_WAITING
    chair = next(chair for chair in view.chairs if chair.seat == request.seat)
    return NudgeRefusal.AWAY if chair.is_away else None


def is_retry(view: TableView, request: NudgeRequest) -> bool:
    """True when the nudge that raised the count the request saw to the next one was made by the viewer's own chair."""
    own = _own_chair(view)
    made = _nudges_of_seat(view, request.seat)
    return (
        own is not None
        and made is not None
        and request.nudges < made.count
        and made.nudgers[request.nudges] == own.seat
    )


def _has_waited(since: datetime | None, now: datetime) -> bool:
    """Whether `ASK_AGAIN_AFTER` has passed since `since`; a live view of a seated viewer always has a start."""
    assert since is not None  # noqa: S101 - narrows the type; only an ended view has none and it holds no chairs
    return now - since >= timedelta(seconds=ASK_AGAIN_AFTER)


def nudge_refusal(view: TableView, request: NudgeRequest, now: datetime) -> NudgeRefusal | None:
    """Why the viewer of `view` may not nudge as `request` says at `now`, None when it may. A retry of a nudge made is
    no refusal; a request that did not see the seat's current count is refused and changes nothing.
    """
    refusal = _refusal_of_the_seat(view, request)
    if refusal is not None or is_retry(view, request):
        return refusal
    made = _nudges_of_seat(view, request.seat)
    if made is None:
        if not _has_waited(view.waiting_since, now):
            return NudgeRefusal.TOO_EARLY
    elif made.count >= NUDGES_PER_VERSION or not _has_waited(made.last_at, now):
        return NudgeRefusal.ALREADY_NUDGED
    return None if request.nudges == _count_of(made) else NudgeRefusal.ALREADY_NUDGED


def nudge_states(view: TableView) -> dict[int, NudgeState]:
    """The state of each chair the table waits for that is not away, for the viewer of `view`: a seated viewer who is
    not that chair's occupant may nudge it; the chair's own viewer and a watcher see it once it was nudged. Nothing
    while a chair of the hand is open.
    """
    if view.hand is not None and view.hand.waiting_seat is not None:
        return {}
    seated = _own_chair(view) is not None
    awaited = awaited_seats(view)
    states = {
        chair.seat: _state_of_chair(chair, seated=seated)
        for chair in view.chairs
        if chair.seat in awaited and not chair.is_away
    }
    return {seat: state for seat, state in states.items() if state is not None}


def _state_of_chair(chair: ChairView, *, seated: bool) -> NudgeState | None:
    made = chair.nudges
    count = _count_of(made)
    if chair.is_mine:
        return None if made is None else NudgeState(count, may_nudge=False, by_seat=made.by_seat)
    if not seated:
        return None if made is None else NudgeState(count, may_nudge=False, by_seat=None)
    return NudgeState(count, may_nudge=count < NUDGES_PER_VERSION, by_seat=None)


def own_nudges(view: TableView) -> int:
    """The nudges the viewer's own chair has had, which its agent's revision adds."""
    own = _own_chair(view)
    state = None if own is None else nudge_states(view).get(own.seat)
    return 0 if state is None else state.nudges
