from dataclasses import dataclass
from typing import TYPE_CHECKING

from skat.engine.bidding import PassedIn
from skat.engine.deal import next_dealer, positions_from
from skat.engine.declaration import Stage
from skat.engine.narrowing import present
from skat.engine.ramsch import RamschPlaying
from skat.engine.tricks import Playing
from skat.table.auction import AuctionView, auction_view_of
from skat.table.awaiting import turn_seat_of
from skat.table.bock import BockView, bock_view_of
from skat.table.declaring import DeclaringView, declaring_view_of
from skat.table.game_cards import in_deck_order
from skat.table.game_list import (
    RamschResultView,
    ResultView,
    Standing,
    pushes_factor,
    reach_of,
    result_view_of,
    standings_of,
    total_of,
)
from skat.table.hand_state import an_opponents_request_stands, auction_of, declaring_of, game_of, pushing_of
from skat.table.kontra import kontra_view_of
from skat.table.playing import PlayingView, playing_view_of
from skat.table.pushing import PushingView, pushing_view_of
from skat.table.records import CommandRefusal, EndedTable, EndReason, OccupantKind
from skat.table.rules import (
    hand_runs,
    next_settings_of,
    seat_held_in_hand,
    series_number_of,
    series_over,
    waiting_seat_of,
)
from skat.table.turn_state import TurnStateView, turn_state_view_of

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from skat.engine.cards import Card
    from skat.engine.deal import Deal, Position
    from skat.engine.declaration import Declaring
    from skat.engine.schieberamsch import Pushing
    from skat.table.look_ids import StyleId
    from skat.table.records import Chair, EndProposal, NextSettings, Nudges, TableOptions, TableRecord


@dataclass(frozen=True)
class ChairHand:
    """A chair's part of the running hand: where it sits in the order of play and how many cards it holds."""

    position: Position
    card_count: int


@dataclass(frozen=True)
class ChairView:
    """A chair as one viewer sees it; `ready` says its occupant is ready for the next hand,
    by a tap of „Weiter“ or by sitting down while a result is pending, the same for every viewer.

    `is_mine_to_return` is true only for the viewer who stood up from this chair of the running hand, whether it is
    open or taken since: the one chair that viewer may sit in again, so every other open chair is closed to them. It
    stays true on that chair after the viewer sits there again, until the hand ends.

    `turn_state` is what the chair's occupant last stated about its turns, the same for every viewer.

    `continues` is the chair's standing word to continue after each result, shown to its own occupant alone.

    `keep_days` is the days its agent's runner keeps what it remembers of its stay, as the agent's accept named them,
    the same for every viewer; None on a chair whose occupant named none.

    `nudges` are the nudges the chair has had at the table's version, the same for every viewer; None while it has had
    none at this version."""

    seat: int
    occupant_name: str | None
    occupant_kind: OccupantKind | None
    is_mine: bool
    is_away: bool
    ready: bool
    hand: ChairHand | None
    total: int | None
    former_holder_name: str | None
    is_mine_to_return: bool
    turn_state: TurnStateView | None
    continues: bool
    keep_days: int | None
    nudges: Nudges | None


@dataclass(frozen=True)
class HandView:
    """The running hand as one viewer may see it: the dealer, their own cards in deck order, the skat's count.

    `from_skat` is those of the own cards the viewer took from the skat as the declarer, in deck order, from the take
    until two cards lie back; no other viewer is named one.

    `waiting_seat` is the open seat the hand waits for, the same for every viewer; while it is set the hand offers no
    step: no card to play, no value to bid, no word to say.

    `pushing` is the Ramsch's stage before its first card while it runs, and `pushes` how often the skat was pushed on
    unseen so far, through the Ramsch's play, and `push_factor` what they multiply the Ramsch's score by (1 without a
    push and at a table whose pushes do not double); only the seat on turn that holds twelve cards is told cards, the
    ones it may put back.

    `abort` is the seats that voted to abort the hand, None while no proposal stands, the same for every viewer;
    `abortable` says a vote is possible now: a chair of the hand is open.
    """

    dealer_seat: int
    own_cards: tuple[Card, ...]
    from_skat: tuple[Card, ...]
    skat_count: int
    auction: AuctionView
    declaring: DeclaringView | None
    playing: PlayingView | None
    ramsch: bool
    waiting_seat: int | None
    pushing: PushingView | None
    pushes: int
    push_factor: int
    abort: tuple[int, ...] | None
    abortable: bool


@dataclass(frozen=True)
class PassedInView:
    """The hand was passed in: who deals next, named only while three chairs are occupied and the series goes on."""

    next_dealer_seat: int | None


@dataclass(frozen=True)
class AbortedView:
    """The hand was aborted by a vote: who deals next, named only while three chairs are occupied and the series goes
    on.
    """

    next_dealer_seat: int | None


@dataclass(frozen=True)
class EndedView:
    """Why the table ended: for an empty one the whole seconds nobody was there, for an unplayed one the days that
    passed without a deal or step of play, for a closed one without a game the display name of the account that closed
    it; the others are None.

    A table that finished a game also carries what its last series played: `game_count` games and the `standings` of
    every account they seated, ranked by that series' own options. Such a table never names who ended it.
    """

    reason: EndReason
    empty_seconds: int | None
    unplayed_days: int | None
    closed_by_name: str | None
    standings: tuple[Standing, ...] | None
    game_count: int | None


@dataclass(frozen=True)
class SeriesView:
    """Which series of the table this is, 1 for the first, which game of how many it runs, 0 before the first deal,
    and whether the series is over.

    The series is over once its last game is played or it ended early.
    Once it is over, `standings` ranks every account the list seated, the same for every viewer. Between two games
    `end_proposal` names the seat that proposed ending the series, the seats that said yes and the instant it was
    made; once the series is over none stands. `end_refused_by` names the seats whose no, or silence, ended the last
    proposal, until the next deal. Once the series is over, `new_series_asked_at` is the instant the first seat
    chose „Neue Serie“ and the chairs that are ready are the seats that chose it, None until one did. Then
    `next_settings` is what the next series is played with.
    """

    number: int
    game_number: int
    game_count: int
    over: bool
    standings: tuple[Standing, ...] | None
    end_proposal: EndProposal | None
    end_refused_by: frozenset[int]
    new_series_asked_at: datetime | None
    next_settings: NextSettings | None


@dataclass(frozen=True)
class TableView:
    """A live table has no `ended`; an ended one has no chairs, watchers, hand, result, passed-in fact, series,
    series number, options, style or Bock games. A live table without Bock has no `bock`.
    """

    id: str
    version: int
    chairs: tuple[ChairView, ...]
    watchers: int
    hand: HandView | None
    passed_in: PassedInView | None
    aborted: AbortedView | None
    result: ResultView | RamschResultView | None
    series: SeriesView | None
    series_number: int | None
    options: TableOptions | None
    style: StyleId | None
    bock: BockView | None
    ended: EndedView | None = None
    waiting_since: datetime | None = None


def _is_occupied_by(chair: Chair, account_id: str) -> bool:
    return chair.occupant is not None and chair.occupant.account_id == account_id


def _hands_now(
    deal: Deal, state: Declaring | None, playing: Playing | RamschPlaying | None, stage: Pushing | None
) -> Mapping[Position, tuple[Card, ...]]:
    """Each position's cards now: what is left in play, the declarer's own while declaring, a Ramsch stage's cards as
    they lie, else the deal.
    """
    if playing is not None:
        return playing.hands
    if state is not None:
        return {**deal.hands, state.declarer: state.hand}
    return deal.hands if stage is None else stage.deal.hands


def _skat_count(deal: Deal, state: Declaring | None, stage: Pushing | None) -> int:
    """The cards of the skat as it lies: the declarer's while he declares, a stage's while a Ramsch is pushed."""
    if state is not None:
        return len(state.skat)
    return len(deal.skat if stage is None else stage.deal.skat)


def _skat_in_a_hand(deal: Deal, state: Declaring | None) -> frozenset[Card]:
    """The skat's cards while the declarer holds them among his twelve: from the take until two cards lie back."""
    return frozenset(deal.skat) if state is not None and state.stage is Stage.DISCARDING else frozenset()


def _acting_positions(
    viewer_positions: frozenset[Position], waiting_seat: int | None, waits_for_an_answer: bool
) -> frozenset[Position]:
    """The positions from which the viewer may act: none while a chair of the hand is open or the game waits for the
    answer to an opponent's request, so no card and no word is offered then.
    """
    return frozenset() if waiting_seat is not None or waits_for_an_answer else viewer_positions


def _abort_votes(table: TableRecord) -> tuple[int, ...] | None:
    """The seats that voted to abort the hand, in seat order; None while no proposal stands."""
    return tuple(sorted(table.progress.abort_yes)) or None


def _hand_views(table: TableRecord, viewer_account_id: str) -> tuple[HandView | None, dict[int, ChairHand]]:
    """The hand view and each seat's part of it; both are empty while no hand runs."""
    if table.hand is None:
        return None, {}
    # The store writes the dealer with the hand.
    dealer = present(table.dealer)
    positions = positions_from(dealer)
    state = declaring_of(table)
    playing = game_of(table)
    stage = pushing_of(table)
    hands = _hands_now(table.hand, state, playing, stage)
    viewer_positions = frozenset(
        positions[chair.seat] for chair in table.chairs if _is_occupied_by(chair, viewer_account_id)
    )
    own_cards = {card for position in viewer_positions for card in hands[position]}
    waiting_seat = waiting_seat_of(table)
    acting_positions = _acting_positions(
        viewer_positions, waiting_seat, an_opponents_request_stands(playing, table.progress.give_up)
    )
    pushes = 0 if stage is None else stage.pushes
    hand_view = HandView(
        dealer,
        in_deck_order(own_cards),
        in_deck_order(own_cards & _skat_in_a_hand(table.hand, state)),
        _skat_count(table.hand, state, stage),
        auction_view_of(table, viewer_account_id, dealer, waiting=waiting_seat is not None),
        declaring_view_of(
            state,
            dealer,
            () if state is None else hands[state.declarer],
            shown=table.progress.shortening_refused_by is not None,
        ),
        playing_view_of(
            playing,
            dealer,
            acting_positions,
            show_running_points=table.options.show_running_points,
            asked=table.progress.give_up,
            shortening_refused_by=table.progress.shortening_refused_by,
            played_open=table.progress.played_open,
            kontra=kontra_view_of(table, playing, dealer, acting_positions) if isinstance(playing, Playing) else None,
        ),
        isinstance(playing, RamschPlaying) or (stage is not None and state is None),
        waiting_seat,
        pushing_view_of(stage, table.options, table.progress.pushing, dealer, acting_positions),
        pushes,
        pushes_factor(pushes, table.options),
        _abort_votes(table),
        waiting_seat is not None,
    )
    return hand_view, {seat: ChairHand(position, len(hands[position])) for seat, position in positions.items()}


def _total_shown(table: TableRecord, chair: Chair) -> int | None:
    """No chair shows a total before its table's first result, except from a later series' first deal on, when every
    occupied chair shows 0 until that series' first result.
    """
    in_a_later_series = table.series is not None and table.series.number > 1
    if chair.occupant is None or not (table.game_list or in_a_later_series):
        return None
    return total_of(table.game_list, chair.occupant.account_id, reach_of(table.options))


def _passed_in_view(table: TableRecord) -> PassedInView | None:
    """What the stored steps say between hands: set only while no hand runs and the steps ended in three passes."""
    if hand_runs(table) or table.dealer is None or not isinstance(auction_of(table).result, PassedIn):
        return None
    return PassedInView(_next_dealer_seat(table))


def _aborted_view(table: TableRecord) -> AbortedView | None:
    """Set only while no hand runs and the vote ended the last one."""
    if hand_runs(table) or not table.progress.aborted:
        return None
    return AbortedView(_next_dealer_seat(table))


def _next_dealer_seat(table: TableRecord) -> int | None:
    """Who deals next, named only while three chairs are occupied and the series goes on."""
    three_seated = all(chair.occupant is not None for chair in table.chairs)
    return next_dealer(table.dealer) if table.dealer is not None and three_seated and not series_over(table) else None


def _series_view(table: TableRecord) -> SeriesView | None:
    if table.series is None:
        return None
    over = series_over(table)
    return SeriesView(
        table.series.number,
        table.series.deals,
        table.series.length,
        over,
        standings_of(table.game_list, reach_of(table.options)) if over else None,
        None if over else table.series.end_proposal,
        frozenset() if over else table.series.end_refused_by,
        table.series.new_series_asked_at if over else None,
        next_settings_of(table) if over else None,
    )


@dataclass(frozen=True)
class CommandResult:
    """What a table command did: the table as the actor sees it, and why it changed nothing if it did not."""

    view: TableView
    refusal: CommandRefusal | None = None
    holder: str | None = None


def _ended_view_of(table: EndedTable) -> TableView:
    played = table.last_series
    return TableView(
        id=table.id.value,
        version=table.version,
        chairs=(),
        watchers=0,
        hand=None,
        passed_in=None,
        aborted=None,
        result=None,
        series=None,
        series_number=None,
        options=None,
        style=None,
        bock=None,
        ended=EndedView(
            table.ending.reason,
            table.ending.empty_seconds,
            table.ending.unplayed_days,
            table.ending.closed_by_name if played is None else None,
            None if played is None else standings_of(played.game_list, reach_of(played.options)),
            None if played is None else len(played.game_list),
        ),
    )


def _chair_views(
    table: TableRecord,
    viewer_account_id: str,
    connected_accounts: frozenset[str],
    chair_hands: dict[int, ChairHand],
    now: datetime | None,
) -> tuple[ChairView, ...]:
    seat_to_return_to = seat_held_in_hand(table, viewer_account_id)
    return tuple(
        ChairView(
            seat=chair.seat,
            occupant_name=None if chair.occupant is None else chair.occupant.display_name,
            occupant_kind=None if chair.occupant is None else chair.occupant.kind,
            is_mine=_is_occupied_by(chair, viewer_account_id),
            is_away=chair.occupant is not None
            and chair.occupant.account_id != viewer_account_id
            and chair.occupant.account_id not in connected_accounts,
            ready=chair.ready,
            hand=chair_hands.get(chair.seat),
            total=_total_shown(table, chair),
            former_holder_name=table.progress.former_holder_name(chair.seat),
            is_mine_to_return=chair.seat == seat_to_return_to,
            turn_state=turn_state_view_of(chair.turn_state, now),
            continues=chair.continues and _is_occupied_by(chair, viewer_account_id),
            keep_days=None if chair.occupant is None else chair.occupant.keep_days,
            nudges=chair.nudges if chair.nudges is not None and chair.nudges.version == table.version else None,
        )
        for chair in table.chairs
    )


def view_of(
    table: TableRecord | EndedTable,
    viewer_account_id: str,
    connected_accounts: frozenset[str],
    now: datetime | None = None,
) -> TableView:
    """The table as one account sees it: only the viewer's own chair is marked mine. A chair shows thinking only when
    given `now`, the stamping clock.

    The watchers are the connected accounts without a chair, each counted once. A chair is away when its occupant is not
    the viewer and has no connected stream; nothing is stored for it. While a hand runs, every chair shows its position
    and card count, and only the viewer's own cards are named: the declarer's hold the skat from the take to the
    put-back, when his view alone says which of them came from it, and an ouvert game's cards, or a declarer's after an
    opponent refused his shortening, are open to all. The
    skat is otherwise a count. While a game is played, the cards and counts are those still held, and played cards are
    shown only in the trick in progress and the last completed one. Between hands the view says whether the last hand
    was passed in or aborted by a vote and, while three chairs are occupied and the series goes on, who deals next;
    after a played game it carries the result, the same for every viewer. A table with a series says which game of how
    many runs and whether the series is over, and carries the standings once it is. A table with Bock says how many Bock
    games are still to come and by what the running or next game's list score is multiplied.
    `series_number` counts a table with no series as in its first. An ended table holds nothing of a hand; it names who
    closed it only when it finished no game.
    """
    if isinstance(table, EndedTable):
        return _ended_view_of(table)
    seated = {chair.occupant.account_id for chair in table.chairs if chair.occupant is not None}
    hand_view, chair_hands = _hand_views(table, viewer_account_id)
    return TableView(
        id=table.id.value,
        version=table.version,
        watchers=len(connected_accounts - seated),
        chairs=_chair_views(table, viewer_account_id, connected_accounts, chair_hands, now),
        hand=hand_view,
        passed_in=_passed_in_view(table),
        aborted=_aborted_view(table),
        result=result_view_of(table),
        series=_series_view(table),
        series_number=series_number_of(table),
        options=table.options,
        style=table.style,
        bock=bock_view_of(table),
        waiting_since=table.waiting_since,
    )


@dataclass(frozen=True)
class PausedChairView:
    """A chair of a paused table: who sits there, whether it is the viewer's own and its running total."""

    seat: int
    occupant_name: str | None
    is_mine: bool
    total: int | None


@dataclass(frozen=True)
class PausedEntryView:
    """A table on which a hand was dealt, as its chair holder's start page lists it.

    The game number and length are None for a table without a series; `turn_seat` is the seat whose move the running
    hand waits for, None between hands, and `result_waits` says a played game's result stands. It names no card, no
    card count, no skat, no watcher and no account. `ends_at` is the instant the table ends, in UTC, and
    `opener_name` the name its opener had when he opened it, None for a table opened before the name was kept.
    """

    id: str
    chairs: tuple[PausedChairView, ...]
    game_number: int | None
    game_count: int | None
    turn_seat: int | None
    result_waits: bool
    ends_at: datetime
    opener_name: str | None


def paused_entry_of(
    table: TableRecord, viewer_account_id: str, ends_at: datetime, opener_name: str | None
) -> PausedEntryView:
    """The table for the viewer as the paused list shows it, projected from the table view with nobody connected."""
    view = view_of(table, viewer_account_id, frozenset())
    return PausedEntryView(
        id=view.id,
        chairs=tuple(
            PausedChairView(chair.seat, chair.occupant_name, chair.is_mine, chair.total) for chair in view.chairs
        ),
        game_number=None if view.series is None else view.series.game_number,
        game_count=None if view.series is None else view.series.game_count,
        turn_seat=turn_seat_of(view.hand),
        result_waits=view.result is not None,
        ends_at=ends_at,
        opener_name=opener_name,
    )
