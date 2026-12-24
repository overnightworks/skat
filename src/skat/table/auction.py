from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from skat.engine.bidding import (
    LOWEST_BID,
    VALID_BIDS,
    Auction,
    Awaiting,
    Bid,
    Declared,
    Hold,
    Pass,
    PassedIn,
    Play,
    auction_step,
    bids_ahead,
)
from skat.engine.deal import positions_from, seats_from
from skat.engine.value import HandValue, game_values
from skat.table.bock import bock_after
from skat.table.game_list import passed_in_hand_of
from skat.table.hand_state import auction_of, declared_in_the_stage_of
from skat.table.records import Decision, Refusal
from skat.table.rules import acting_position, seat_of

if TYPE_CHECKING:
    from skat.engine.bidding import AuctionStep
    from skat.engine.deal import Position
    from skat.table.game_list import PassedInHand
    from skat.table.records import Actor, AuctionPlan, Chair, TableRecord

AUCTION_STEP_COMMAND: Final = "auction-step"


class AuctionAction(StrEnum):
    BID = "bid"
    HOLD = "hold"
    PASS = "pass"  # noqa: S105 - the word for dropping out of the auction and no password
    PLAY = "play"


_STEPS_WITHOUT_VALUE: Final = {AuctionAction.HOLD: Hold, AuctionAction.PASS: Pass, AuctionAction.PLAY: Play}
_ACTION_OF_STEP: Final = {
    Bid: AuctionAction.BID,
    Hold: AuctionAction.HOLD,
    Pass: AuctionAction.PASS,
    Play: AuctionAction.PLAY,
}


@dataclass(frozen=True)
class AuctionCommand:
    """A step in the auction; the actor's seat and position come from the session, never from the client."""

    command_id: str
    table_id: str
    version: int
    action: AuctionAction
    value: int | None


def step_of(action: AuctionAction, value: int | None, position: Position) -> AuctionStep:
    """The engine's step for an action; only a bid carries a value, as the body and the stored check guarantee."""
    if value is not None:
        return Bid(position, value)
    return _STEPS_WITHOUT_VALUE[action](position)


def action_of(step: AuctionStep) -> AuctionAction:
    return _ACTION_OF_STEP[type(step)]


def auction_payload(command: AuctionCommand) -> str:
    """The receipt's payload: a retry repeats its original version, so another version is another request."""
    value = "" if command.value is None else command.value
    return f"{command.table_id}:{command.version}:{command.action.value}:{value}"


def _ramsch_on_the_third_pass(table: TableRecord) -> bool:
    ramsch = table.options.ramsch
    return ramsch is not None and ramsch.occasion.on_the_third_pass


def _recorded_pass_in(table: TableRecord) -> PassedInHand | None:
    """What the table records of the running hand once all three passed it in: who sat in it, kept only where the
    Baguette option counts it.
    """
    return None if table.options.baguette is None else passed_in_hand_of(table)


def decide_step(table: TableRecord, actor: Actor, command: AuctionCommand) -> Decision:
    """One step of the auction: no hand, then no chair, then a stale version, then the engine's reason."""
    position = acting_position(table, actor, command.version)
    if isinstance(position, Refusal):
        return Decision(table, position)
    return apply_step(table, step_of(command.action, command.value, position))


def apply_step(table: TableRecord, step: AuctionStep) -> Decision:
    """The table after one step of the auction, the engine's reason when it refuses; the one place a step is stored,
    whoever takes it, the player or a plan of the seat on turn.

    At a table that plays no Ramsch on the third pass the third pass ends the hand: its cards and plans go, its steps
    stay until the next deal, a table with the Baguette option keeps who sat in it, and the Bock rounds are asked. At a
    table that does the hand stays and its steps start the Ramsch, whose end asks the Bock rounds.
    """
    outcome = auction_step(auction_of(table), step)
    if outcome.refusal is not None:
        return Decision(table, outcome.refusal)
    steps = (*table.progress.auction, step)
    changed = replace(table, version=table.version + 1, progress=replace(table.progress, auction=steps))
    result = outcome.auction.result
    if isinstance(result, PassedIn) and not _ramsch_on_the_third_pass(table):
        recorded = _recorded_pass_in(table)
        changed = replace(
            changed,
            hand=None,
            progress=replace(changed.progress, seats_held=frozenset(), plans=frozenset()),
            passed_in_hands=table.passed_in_hands if recorded is None else (*table.passed_in_hands, recorded),
            bock=bock_after(table, result, recorded),
        )
    return Decision(changed)


@dataclass(frozen=True)
class AuctionWord:
    """A word a chair said; a hold carries the standing bid it answered, a pass no value."""

    seat: int
    action: AuctionAction
    value: int | None


@dataclass(frozen=True)
class AuctionDeclared:
    seat: int
    value: int


@dataclass(frozen=True)
class AuctionView:
    """The auction as one viewer may see it; `values` lists what the viewer may bid, only on their turn to bid.

    `facing_seat` is the chair the player on turn bids against or answers, absent when nobody is faced. `words` holds
    each chair's latest word and `steps` every word in the order it was said, so a viewer is told each step a plan took
    as its chair's own. `plan` is the viewer's own plan for the auction, `bids_ahead` whether a turn to bid lies ahead
    of the viewer, and `hand_values` what the viewer's own cards reach in each game while the auction runs: nobody
    else is told any.
    """

    turn_seat: int | None
    facing_seat: int | None
    awaiting: Awaiting | None
    standing: int | None
    values: tuple[int, ...]
    words: tuple[AuctionWord, ...]
    steps: tuple[AuctionWord, ...]
    declared: AuctionDeclared | None
    plan: AuctionPlan | None
    bids_ahead: bool
    hand_values: tuple[HandValue, ...]


def _word_value(step: AuctionStep, standing: int | None) -> int | None:
    if isinstance(step, Bid):
        return step.value
    if isinstance(step, Hold):
        return standing
    if isinstance(step, Play):
        return LOWEST_BID
    return None


def _faced(auction: Auction) -> Position | None:
    if auction.result is not None or auction.awaiting is Awaiting.PLAY:
        return None
    return auction.responder if auction.awaiting is Awaiting.BID else auction.bidder


def _words_said(steps: tuple[AuctionStep, ...], seats: dict[Position, int]) -> tuple[AuctionWord, ...]:
    """Every stored step as its chair's word in the order taken, folded because the engine keeps no history."""
    said: list[AuctionWord] = []
    auction = Auction.start()
    for step in steps:
        said.append(AuctionWord(seats[step.position], action_of(step), _word_value(step, auction.standing)))
        auction = auction_step(auction, step).auction
    return tuple(said)


def _latest_words(said: tuple[AuctionWord, ...]) -> tuple[AuctionWord, ...]:
    """Each chair's latest word in seat order."""
    latest = {word.seat: word for word in said}
    return tuple(latest[seat] for seat in sorted(latest))


def _hand_values(table: TableRecord, viewer: Chair | None, dealer: int, *, running: bool) -> tuple[HandValue, ...]:
    """What the viewer's ten cards reach in each game: told to a seated viewer alone, while the auction runs."""
    if not running or viewer is None or table.hand is None:
        return ()
    return game_values(table.hand.hands[positions_from(dealer)[viewer.seat]])


def _viewer_to_bid(auction: Auction, viewer: Chair | None, seats: dict[Position, int]) -> bool:
    """Whether the viewer is the chair that bids next in the running auction."""
    return (
        auction.result is None
        and auction.awaiting is Awaiting.BID
        and viewer is not None
        and viewer.seat == seats[auction.actor]
    )


def auction_view_of(table: TableRecord, viewer_account_id: str, dealer: int, *, waiting: bool) -> AuctionView:
    """The running hand's auction for one account; only the viewer whose turn it is to bid is told the values, and
    nobody while the hand `waiting` for a sitter.
    """
    seats = seats_from(dealer)
    auction = auction_of(table)
    viewer = seat_of(table, viewer_account_id)
    running = auction.result is None
    my_turn_to_bid = not waiting and _viewer_to_bid(auction, viewer, seats)
    standing = auction.standing
    faced = _faced(auction)
    declared = auction.result if isinstance(auction.result, Declared) else declared_in_the_stage_of(table)
    said = _words_said(table.progress.auction, seats)
    return AuctionView(
        turn_seat=seats[auction.actor] if running else None,
        facing_seat=None if faced is None else seats[faced],
        awaiting=auction.awaiting if running else None,
        standing=standing,
        values=tuple(value for value in VALID_BIDS if standing is None or value > standing) if my_turn_to_bid else (),
        words=_latest_words(said),
        steps=said,
        declared=None if declared is None else AuctionDeclared(seats[declared.declarer], declared.value),
        plan=None if viewer is None else table.progress.plan_of(viewer.seat),
        bids_ahead=viewer is not None and bids_ahead(auction, positions_from(dealer)[viewer.seat]),
        hand_values=_hand_values(table, viewer, dealer, running=running),
    )
