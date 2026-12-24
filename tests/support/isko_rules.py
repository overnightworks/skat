"""The rules of following suit and of winning a trick in the ISkO's own terms, so that no expected answer comes from
the engine's sorting.
"""

from typing import TYPE_CHECKING

from skat.engine.cards import Rank, Suit
from skat.engine.deal import Position
from skat.engine.games import GameKind
from skat.engine.tricks import PlayRefusal

if TYPE_CHECKING:
    from skat.engine.cards import Card

TRUMP = "trump"
JACKS_UPWARDS = (Suit.KARO, Suit.HERZ, Suit.PIK, Suit.KREUZ)
UPWARDS = (Rank.SEVEN, Rank.EIGHT, Rank.NINE, Rank.QUEEN, Rank.KING, Rank.TEN, Rank.ACE)
NULL_UPWARDS = (Rank.SEVEN, Rank.EIGHT, Rank.NINE, Rank.TEN, Rank.JACK, Rank.QUEEN, Rank.KING, Rank.ACE)


def suit_of(card: Card, kind: GameKind) -> Suit | str:
    """The four jacks and the trump suit are trump, except in Null."""
    if kind is not GameKind.NULL and (card.rank is Rank.JACK or card.suit is kind.suit):
        return TRUMP
    return card.suit


def _height(card: Card, kind: GameKind) -> int:
    """The place of a card within its suit: the jacks top the trumps, and Null ranks the ten below the jack."""
    if kind is GameKind.NULL:
        return NULL_UPWARDS.index(card.rank)
    if card.rank is Rank.JACK:
        return len(UPWARDS) + JACKS_UPWARDS.index(card.suit)
    return UPWARDS.index(card.rank)


def beats(card: Card, other: Card, kind: GameKind) -> bool:
    """A trump beats a plain card, and within one suit the higher card beats the lower."""
    if suit_of(card, kind) != suit_of(other, kind):
        return suit_of(card, kind) == TRUMP
    return _height(card, kind) > _height(other, kind)


def may_play(hand: tuple[Card, ...], first: Card | None, kind: GameKind) -> tuple[Card, ...]:
    """Whoever holds a card of the suit led must play one; whoever holds none, and the leader, may play any."""
    if first is None:
        return hand
    following = tuple(card for card in hand if suit_of(card, kind) == suit_of(first, kind))
    return following or hand


def assert_every_card_follows_the_rule(course, play, kind: GameKind) -> None:
    """At every turn of the course `play` accepts exactly the cards that may be played."""
    for state in course.states[:-1]:
        hand = state.hands[state.turn]
        legal = may_play(hand, state.current[0] if state.current else None, kind)
        for card in hand:
            outcome = play(state, state.turn, card)
            if card in legal:
                assert outcome.refusal is None
            else:
                assert outcome.refusal is PlayRefusal.MUST_FOLLOW
                assert outcome.state == state


def assert_each_trick_goes_to_its_winning_card(tricks, kind: GameKind) -> None:
    """The one card that followed or trumped and that none beats takes the trick, and its player leads next."""
    positions = tuple(Position)
    for trick in tricks:
        led = suit_of(trick.cards[0], kind)
        (winner,) = [
            place
            for place, card in enumerate(trick.cards)
            if suit_of(card, kind) in (led, TRUMP) and not any(beats(other, card, kind) for other in trick.cards)
        ]
        assert trick.taker is positions[(positions.index(trick.leader) + winner) % 3]
    assert [trick.leader for trick in tricks[1:]] == [trick.taker for trick in tricks[:-1]]
