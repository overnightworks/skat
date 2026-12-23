"""Hypothesis strategies for hands of Skat: every step is chosen among those the engine itself admits."""

from dataclasses import dataclass
from itertools import combinations
from typing import TYPE_CHECKING

from hypothesis import strategies as st

from skat.engine.bidding import VALID_BIDS, Auction, AuctionStep, Bid, Declared, Hold, Pass, Play, auction_step
from skat.engine.deal import Deal, Position, deal
from skat.engine.declaration import (
    Announcement,
    Declare,
    Declaring,
    DeclaringStep,
    PutBack,
    Stage,
    TakeSkat,
    declaring_step,
)
from skat.engine.games import GameKind
from skat.engine.giving_up import give_up, opponent_gives_up, shorten, throw_down
from skat.engine.ramsch import RamschPlaying, play_ramsch_card, start_ramsch
from skat.engine.schieberamsch import (
    DeclareGrandHand,
    GrandHandRule,
    Push,
    Pushing,
    PushingRule,
    PushOptions,
    PushStep,
    Put,
    RamschOn,
    Take,
    pushing_step,
)
from skat.engine.tricks import CardPlayed, PlayedOut, Playing, TenTricks, play_card, start_play

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from skat.engine.cards import Card


@dataclass(frozen=True)
class Course[State, Step]:
    """The steps taken from a start: `states[n]` is the state after the first n of them."""

    states: tuple[State, ...]
    steps: tuple[Step, ...]

    @property
    def start(self) -> State:
        return self.states[0]

    @property
    def end(self) -> State:
        return self.states[-1]

    def __repr__(self) -> str:
        """A failing example names what reproduces it, not every state between."""
        return f"Course(start={self.start!r}, steps={self.steps!r})"


def _course[State, Step](
    draw: st.DrawFn,
    start: State,
    candidates: Callable[[State], Iterable[Step]],
    after: Callable[[State, Step], State | None],
    over: Callable[[State], bool],
) -> Course[State, Step]:
    """Steps until `over`: first the kind of step, then one of that kind, its first few as often as all of them, so that
    an auction stays low as often as it climbs. `after` gives none for a step the engine refuses.
    """
    states, steps = [start], []
    while not over(states[-1]):
        admitted: dict[type, list[tuple[Step, State]]] = {}
        for step in candidates(states[-1]):
            if (state := after(states[-1], step)) is not None:
                admitted.setdefault(type(step), []).append((step, state))
        of_one_kind = draw(st.sampled_from(list(admitted.values())))
        step, state = draw(st.sampled_from(of_one_kind[:3]) | st.sampled_from(of_one_kind))
        steps.append(step)
        states.append(state)
    return Course(tuple(states), tuple(steps))


def deals() -> st.SearchStrategy[Deal]:
    return st.builds(deal, st.randoms(use_true_random=False))


def _after_auction_step(auction: Auction, step: AuctionStep) -> Auction | None:
    outcome = auction_step(auction, step)
    return None if outcome.refusal is not None else outcome.auction


def _auction_candidates(auction: Auction) -> Iterable[AuctionStep]:
    actor = auction.actor
    return (Pass(actor), Hold(actor), Play(actor), *(Bid(actor, value) for value in VALID_BIDS))


@st.composite
def auctions(draw: st.DrawFn) -> Course[Auction, AuctionStep]:
    return _course(
        draw, Auction.start(), _auction_candidates, _after_auction_step, lambda auction: auction.result is not None
    )


def _after_declaring_step(state: Declaring, step: DeclaringStep) -> Declaring | None:
    outcome = declaring_step(state, step)
    return None if outcome.refusal is not None else outcome.state


@dataclass(frozen=True)
class DeclaredHand:
    """A deal, its auction won by a declarer and the declaring that follows."""

    deal: Deal
    declaring: Course[Declaring, DeclaringStep]


@st.composite
def declared_hands(draw: st.DrawFn, kinds: tuple[GameKind, ...] = tuple(GameKind)) -> DeclaredHand:
    dealt = draw(deals())
    result = draw(auctions().map(lambda course: course.end.result).filter(lambda each: isinstance(each, Declared)))
    kind = draw(st.sampled_from(kinds))

    def candidates(state: Declaring) -> Iterable[DeclaringStep]:
        yield TakeSkat()
        yield from (PutBack(pair) for pair in combinations(state.hand, 2))
        for hand in (True, False):
            for ouvert in (False, True):
                yield from (Declare(kind, hand, ouvert, announcement) for announcement in Announcement)

    declaring = _course(
        draw,
        Declaring.start(result, dealt),
        candidates,
        _after_declaring_step,
        lambda state: state.stage is Stage.DECLARED,
    )
    return DeclaredHand(dealt, declaring)


def _card_course[State: TenTricks](
    draw: st.DrawFn, start: State, play: Callable[[State, Position, Card], State | None]
) -> Course[State, CardPlayed]:
    """Cards until the game ends: from a drawn place in the hand on turn, the first card the engine admits."""
    states, steps = [start], []
    while (state := states[-1]).result is None:
        hand = state.hands[state.turn]
        place = draw(st.integers(0, len(hand) - 1))
        for card in hand[place:] + hand[:place]:
            if (following := play(state, state.turn, card)) is not None:
                steps.append(CardPlayed(state.turn, card))
                states.append(following)
                break
    return Course(tuple(states), tuple(steps))


def _after_card(state: Playing, position: Position, card: Card) -> Playing | None:
    outcome = play_card(state, position, card)
    return None if outcome.refusal is not None else outcome.state


def _after_ramsch_card(state: RamschPlaying, position: Position, card: Card) -> RamschPlaying | None:
    outcome = play_ramsch_card(state, position, card)
    return None if outcome.refusal is not None else outcome.state


@st.composite
def games(draw: st.DrawFn, kinds: tuple[GameKind, ...] = tuple(GameKind)) -> Course[Playing, CardPlayed]:
    """A declared game played card by card until the engine ends it."""
    declared = draw(declared_hands(kinds))
    return _card_course(draw, start_play(declared.declaring.end, declared.deal), _after_card)


@st.composite
def ended_games(draw: st.DrawFn) -> PlayedOut:
    """A game ended by its cards, or at any card before by a side throwing down, giving up or shortening."""
    course = draw(games())
    state = draw(st.just(course.end) | st.sampled_from(course.states))
    if state.result is not None:
        return state.result
    outcomes = (
        *(throw_down(state, position) for position in Position),
        give_up(state, consented=True),
        opponent_gives_up(state),
        *(shorten(state, all_agreed=True, claim=claim) for claim in Announcement),
    )
    return draw(st.sampled_from([outcome.state.result for outcome in outcomes if outcome.refusal is None]))


@dataclass(frozen=True)
class PushedHand:
    """The stage before a Ramsch at a table with these options."""

    options: PushOptions
    pushing: Course[Pushing, PushStep]


@st.composite
def pushed_hands(draw: st.DrawFn) -> PushedHand:
    options = PushOptions(draw(st.sampled_from(PushingRule)), draw(st.sampled_from(GrandHandRule)))

    def candidates(state: Pushing) -> Iterable[PushStep]:
        turn = state.turn
        cards = combinations(state.deal.hands[turn], 2)
        return (Take(turn), Push(turn), DeclareGrandHand(turn), *(Put(turn, pair) for pair in cards))

    def after(state: Pushing, step: PushStep) -> Pushing | None:
        outcome = pushing_step(state, step, options)
        return None if outcome.refusal is not None else outcome.state

    course = _course(draw, Pushing.start(draw(deals())), candidates, after, lambda state: state.result is not None)
    return PushedHand(options, course)


@st.composite
def ramsches(draw: st.DrawFn) -> Course[RamschPlaying, CardPlayed]:
    """A Ramsch on the cards as the pushing left them, played card by card to its end."""
    pushed = draw(pushed_hands().filter(lambda each: each.pushing.end.result == RamschOn()))
    return _card_course(draw, start_ramsch(pushed.pushing.end.deal), _after_ramsch_card)
