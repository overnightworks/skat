import pytest

from skat.engine.cards import DECK, Card, Rank, Suit
from skat.engine.games import GameKind, Trump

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
