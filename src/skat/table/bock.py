from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from skat.engine.bock import BockRounds, BockTrigger, TotalChange, bock_triggered, games_left
from skat.engine.kontra import Doubling
from skat.table.game_list import PassedInHand, bock_factor_of, totals_of
from skat.table.hand_state import doubling_of, is_ramsch_round
from skat.table.rules import bock_rounds_after, current_series_of, series_games_left

if TYPE_CHECKING:
    from skat.engine.bidding import PassedIn
    from skat.engine.bock import BockOptions
    from skat.engine.ramsch import RamschPlayedOut
    from skat.engine.tricks import PlayedOut
    from skat.table.game_list import GameEntry
    from skat.table.records import PlayedSeries, TableRecord


@dataclass(frozen=True)
class BockView:
    """The Bock games still to come, the running one included, and what the running or next game's list score is
    multiplied by; the same for every viewer.
    """

    games_left: int
    factor: int


def _with_hand(played: PlayedSeries, hand: GameEntry | PassedInHand) -> PlayedSeries:
    if isinstance(hand, PassedInHand):
        return replace(played, passed_in_hands=(*played.passed_in_hands, hand))
    return replace(played, game_list=(*played.game_list, hand))


def _total_changes(table: TableRecord, hand: GameEntry | PassedInHand) -> tuple[TotalChange, ...]:
    """Each seated account's total before the running hand and after its points and Baguettes together."""
    played = current_series_of(table)
    before, after = totals_of(played), totals_of(_with_hand(played, hand))
    accounts = (chair.occupant.account_id for chair in table.chairs if chair.occupant is not None)
    return tuple(TotalChange(before[account], after[account]) for account in accounts)


def bock_after(
    table: TableRecord, ended: PlayedOut | PassedIn | RamschPlayedOut, hand: GameEntry | PassedInHand | None
) -> BockRounds:
    """The pending Bock rounds once the table's running hand has ended; `hand` is what the table records of it, its
    list entry or its passed-in hand, None for a passed-in hand at a table that keeps none.

    The hand, a Ramsch included, uses up a Bock game, or a Ramsch-round game while no Bock game is pending, and meets
    the table's triggers; the series' last game lets every round lapse. A game of a Ramsch
    round was passed by nobody, so it does not meet `passed-in`.
    """

    def triggered_by(options: BockOptions) -> bool:
        totals = () if hand is None else _total_changes(table, hand)
        triggers = options.triggers - {BockTrigger.PASSED_IN} if is_ramsch_round(table) else options.triggers
        return bock_triggered(triggers, ended, doubling_of(table) or Doubling.start(), totals)

    return bock_rounds_after(table, triggered_by)


def bock_view_of(table: TableRecord) -> BockView | None:
    """The pending games for any viewer; None at a table without Bock.

    The games left are capped by the games the series still deals.
    """
    options = table.options.bock
    if options is None:
        return None
    left = games_left(table.bock, options.overlap)
    series_left = series_games_left(table)
    if series_left is not None:
        left = min(left, series_left)
    return BockView(left, bock_factor_of(table))
