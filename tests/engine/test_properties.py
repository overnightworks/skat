"""Rules of Skat that hold for every deal and every legal course of play.

The rules are stated here in the ISkO's own terms, so that no expected answer comes from the engine's sorting.
"""

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from skat.engine.bidding import VALID_BIDS
from skat.engine.cards import DECK, Card, Rank, Suit
from skat.engine.deal import Position
from skat.engine.games import GameKind
from skat.engine.play import legal_cards, trick_winner
from skat.engine.ramsch import play_ramsch_card
from skat.engine.score import settle
from skat.engine.tricks import Ending, PlayRefusal, play_card
from skat.engine.value import value_of
from tests.support.engine_strategies import deals, ended_games, games, ramsches

SUIT_AND_GRAND = (GameKind.KARO, GameKind.HERZ, GameKind.PIK, GameKind.KREUZ, GameKind.GRAND)
TRUMP = "trump"
JACKS_UPWARDS = (Suit.KARO, Suit.HERZ, Suit.PIK, Suit.KREUZ)
UPWARDS = (Rank.SEVEN, Rank.EIGHT, Rank.NINE, Rank.QUEEN, Rank.KING, Rank.TEN, Rank.ACE)
NULL_UPWARDS = (Rank.SEVEN, Rank.EIGHT, Rank.NINE, Rank.TEN, Rank.JACK, Rank.QUEEN, Rank.KING, Rank.ACE)


def suit_of(card: Card, kind: GameKind) -> Suit | str:
    """The four jacks and the trump suit are trump, except in Null."""
    if kind is not GameKind.NULL and (card.rank is Rank.JACK or card.suit is kind.suit):
        return TRUMP
    return card.suit


def height(card: Card, kind: GameKind) -> tuple[bool, int]:
    """The place of a card within its suit: the jacks top the trumps, and Null ranks the ten below the jack."""
    if kind is GameKind.NULL:
        return False, NULL_UPWARDS.index(card.rank)
    if card.rank is Rank.JACK:
        return True, JACKS_UPWARDS.index(card.suit)
    return False, UPWARDS.index(card.rank)


def beats(card: Card, other: Card, kind: GameKind) -> bool:
    """A trump beats a plain card, and within one suit the higher card beats the lower."""
    if suit_of(card, kind) != suit_of(other, kind):
        return suit_of(card, kind) == TRUMP
    return height(card, kind) > height(other, kind)


def may_play(hand: tuple[Card, ...], first: Card | None, kind: GameKind) -> tuple[Card, ...]:
    """Whoever holds a card of the suit led must play one; whoever holds none, and the leader, may play any."""
    if first is None:
        return hand
    following = tuple(card for card in hand if suit_of(card, kind) == suit_of(first, kind))
    return following or hand


def card_points(cards) -> int:
    return sum(card.points for card in cards)


@given(deals())
def test_a_deal_hands_out_the_32_different_cards_as_three_tens_and_a_skat_of_two(dealt) -> None:
    hands = tuple(dealt.hands.values())
    assert [len(hand) for hand in hands] == [10, 10, 10]
    assert len(dealt.skat) == 2
    everything = [card for hand in hands for card in hand] + list(dealt.skat)
    assert len(set(everything)) == 32
    assert set(everything) == set(DECK)


@given(st.sampled_from(GameKind), st.lists(st.sampled_from(DECK), min_size=2, max_size=11, unique=True), st.booleans())
def test_the_cards_that_may_be_played_are_those_that_follow_suit_else_the_whole_hand(
    kind: GameKind, cards: list[Card], leads: bool
) -> None:
    first, hand = None if leads else cards[0], tuple(cards[1:])
    assert legal_cards(hand, first, kind) == may_play(hand, first, kind)


def follows_the_rule_at_every_card(course, play, kind: GameKind) -> None:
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


@given(games())
def test_a_game_accepts_a_card_exactly_when_the_rule_of_following_suit_allows_it(course) -> None:
    follows_the_rule_at_every_card(course, play_card, course.start.declared.declaration.kind)


@given(ramsches())
def test_a_ramsch_accepts_a_card_exactly_when_the_rule_of_following_suit_in_grand_allows_it(course) -> None:
    follows_the_rule_at_every_card(course, play_ramsch_card, GameKind.GRAND)


@given(games(SUIT_AND_GRAND))
def test_a_suit_or_grand_game_played_out_uses_every_card_once_and_counts_120_points(course) -> None:
    state = course.end
    result = state.result
    assume(result.ending is Ending.PLAYED_OUT)
    declared = result.declared
    taken = [card for trick in result.tricks if trick.taker is declared.declarer for card in trick.cards]
    lost = [card for trick in result.tricks if trick.taker is not declared.declarer for card in trick.cards]

    assert len(result.tricks) == 10
    assert all(hand == () for hand in state.hands.values())
    assert len(taken + lost) == 30
    assert set(taken + lost) | set(declared.skat) == set(DECK)
    assert result.declarer_points == card_points(taken) + card_points(declared.skat)
    assert result.opponents_points == card_points(lost)
    assert result.declarer_points + result.opponents_points == 120
    assert state.tally == result.tally
    assert (result.tally.points.declarer, result.tally.points.opponents) == (card_points(taken), card_points(lost))


@given(games())
def test_the_two_sides_of_a_finished_game_share_120_points_and_ten_tricks(course) -> None:
    result = course.end.result
    assert result.declarer_points + result.opponents_points == 120
    assert result.declarer_tricks + result.opponents_tricks == 10


@given(ramsches())
def test_a_ramsch_uses_every_card_once_and_its_players_and_the_skat_hold_120_points(course) -> None:
    result = course.end.result
    cards = [card for trick in result.tricks for card in trick.cards]

    assert len(result.tricks) == 10
    assert len(cards) == 30
    assert set(cards) | set(result.skat) == set(DECK)
    assert sum(result.tricks_of(position) for position in Position) == 10
    assert sum(result.points_of(position) for position in Position) + card_points(result.skat) == 120


@st.composite
def tricks(draw: st.DrawFn) -> tuple[GameKind, tuple[Card, Card, Card]]:
    """A trick whose later cards follow or trump as often as not, so that ranks are compared."""
    kind = draw(st.sampled_from(GameKind))
    led = draw(st.sampled_from(DECK))
    rivals = [card for card in DECK if card != led and suit_of(card, kind) in (suit_of(led, kind), TRUMP)]
    later = st.sampled_from(rivals) | st.sampled_from([card for card in DECK if card != led])
    second, third = draw(st.lists(later, min_size=2, max_size=2, unique=True))
    return kind, (led, second, third)


@settings(max_examples=150)
@given(tricks())
def test_the_winner_followed_or_trumped_and_no_later_weaker_card_changes_it(drawn) -> None:
    kind, trick = drawn
    winner = trick_winner(trick, kind)
    winning = trick[winner]

    assert suit_of(winning, kind) in (suit_of(trick[0], kind), TRUMP)
    assert not any(beats(card, winning, kind) for card in trick)
    weaker = [card for card in DECK if card not in trick and not beats(card, winning, kind)]
    for later in range(winner + 1, 3):
        for card in weaker:
            changed = (*trick[:later], card, *trick[later + 1 :])
            assert trick_winner((changed[0], changed[1], changed[2]), kind) == winner


def takers_hold_the_winning_card(tricks_taken, kind: GameKind) -> None:
    positions = tuple(Position)
    for trick in tricks_taken:
        led = suit_of(trick.cards[0], kind)
        (winner,) = [
            place
            for place, card in enumerate(trick.cards)
            if suit_of(card, kind) in (led, TRUMP) and not any(beats(other, card, kind) for other in trick.cards)
        ]
        assert trick.taker is positions[(positions.index(trick.leader) + winner) % 3]


@given(games())
def test_each_trick_of_a_game_goes_to_the_player_of_its_winning_card_who_leads_next(course) -> None:
    tricks_taken = course.end.tricks
    takers_hold_the_winning_card(tricks_taken, course.start.declared.declaration.kind)
    assert [trick.leader for trick in tricks_taken[1:]] == [trick.taker for trick in tricks_taken[:-1]]


@given(ramsches())
def test_each_trick_of_a_ramsch_goes_to_the_player_of_its_winning_card_in_grand(course) -> None:
    takers_hold_the_winning_card(course.end.tricks, GameKind.GRAND)


@settings(max_examples=60)
@given(ended_games(), st.none() | st.sampled_from(VALID_BIDS))
def test_a_won_game_writes_its_value_and_a_lost_one_twice_it_as_a_minus_never_below_the_bid(played, other_bid) -> None:
    bid = played.declared.bid if other_bid is None else other_bid
    valuation = value_of(played, bid)
    overbid = valuation.value < bid

    settlement = settle(played, bid)

    assert settlement.won is (valuation.won and not overbid)
    assert settlement.value >= bid
    assert overbid or settlement.value == valuation.value
    assert settlement.score == (settlement.value if settlement.won else -2 * settlement.value)
