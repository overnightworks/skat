import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from skat.engine.cards import DECK, Card, Rank, Suit
from skat.engine.games import GameKind, Trump
from skat.engine.play import legal_cards, trick_winner
from tests.support.isko_rules import TRUMP, beats, may_play, suit_of

_SUITS = {"K": Suit.KARO, "H": Suit.HERZ, "P": Suit.PIK, "C": Suit.KREUZ}
_RANKS = {
    "A": Rank.ACE,
    "10": Rank.TEN,
    "K": Rank.KING,
    "Q": Rank.QUEEN,
    "J": Rank.JACK,
    "9": Rank.NINE,
    "8": Rank.EIGHT,
    "7": Rank.SEVEN,
}


def cards(text: str) -> tuple[Card, ...]:
    """Cards written as suit letter plus rank, such as 'HA PJ C10'."""
    return tuple(Card(_SUITS[word[0]], _RANKS[word[1:]]) for word in text.split())


@pytest.mark.parametrize("kind", [GameKind.KARO, GameKind.HERZ, GameKind.PIK, GameKind.KREUZ])
def test_a_suit_game_ranks_the_jacks_then_the_trump_suit_above_the_plain_suits(kind: GameKind) -> None:
    suit = kind.suit
    assert suit is not None
    suit_ranks = (Rank.ACE, Rank.TEN, Rank.KING, Rank.QUEEN, Rank.NINE, Rank.EIGHT, Rank.SEVEN)
    trumps = cards("CJ PJ HJ KJ") + tuple(Card(suit, rank) for rank in suit_ranks)
    assert len(trumps) == 11
    assert all(kind.playing_suit(trump) is Trump.TRUMP for trump in trumps)
    strengths = [kind.strength(trump) for trump in trumps]
    assert strengths == sorted(strengths, reverse=True)
    assert len(set(strengths)) == 11
    assert sum(kind.playing_suit(candidate) is Trump.TRUMP for candidate in DECK) == 11


def test_grand_has_only_the_four_jacks_as_trump() -> None:
    trumps = [candidate for candidate in DECK if GameKind.GRAND.playing_suit(candidate) is Trump.TRUMP]
    assert trumps == list(cards("CJ PJ HJ KJ"))
    strengths = [GameKind.GRAND.strength(trump) for trump in trumps]
    assert strengths == sorted(strengths, reverse=True)
    assert len(set(strengths)) == 4


@pytest.mark.parametrize(
    ("kind", "order"),
    [
        (GameKind.HERZ, [Rank.ACE, Rank.TEN, Rank.KING, Rank.QUEEN, Rank.NINE, Rank.EIGHT, Rank.SEVEN]),
        (GameKind.GRAND, [Rank.ACE, Rank.TEN, Rank.KING, Rank.QUEEN, Rank.NINE, Rank.EIGHT, Rank.SEVEN]),
        (GameKind.NULL, [Rank.ACE, Rank.KING, Rank.QUEEN, Rank.JACK, Rank.TEN, Rank.NINE, Rank.EIGHT, Rank.SEVEN]),
    ],
)
def test_plain_suits_rank_by_the_games_order(kind: GameKind, order: list[Rank]) -> None:
    plain = [Card(Suit.PIK, rank) for rank in order]
    assert all(kind.playing_suit(each) is Suit.PIK for each in plain)
    strengths = [kind.strength(each) for each in plain]
    assert strengths == sorted(strengths, reverse=True)
    assert len(set(strengths)) == len(order)


@given(st.sampled_from(GameKind), st.lists(st.sampled_from(DECK), min_size=2, max_size=11, unique=True), st.booleans())
def test_the_cards_that_may_be_played_are_those_that_follow_suit_else_the_whole_hand(
    kind: GameKind, drawn: list[Card], leads: bool
) -> None:
    first, hand = None if leads else drawn[0], tuple(drawn[1:])
    assert legal_cards(hand, first, kind) == may_play(hand, first, kind)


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
