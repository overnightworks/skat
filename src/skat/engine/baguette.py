"""The house rule „Brötchen und Baguette“: who is owed a Baguette after hands in the order they were played.

A person who is not the declarer in three hands in a row has a Brötchen, three Brötchen in a row make a Baguette.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

GAMES_IN_A_BROETCHEN: Final = 3
BROETCHEN_IN_A_BAGUETTE: Final = 3
GAMES_IN_A_BAGUETTE: Final = GAMES_IN_A_BROETCHEN * BROETCHEN_IN_A_BAGUETTE


@dataclass(frozen=True)
class CountedHand:
    """A hand that counts: the three people it seated and its declarer, None for a hand nobody declared."""

    seated: tuple[str, str, str]
    declarer: str | None


@dataclass(frozen=True)
class Baguette:
    """A Baguette `person` earned in the hand at index `hand` of those walked."""

    hand: int
    person: str


@dataclass(frozen=True)
class BaguetteCount:
    """The Baguettes in the order earned and, for each person a hand seated, the hands in a row without being declarer
    that stand now.
    """

    baguettes: tuple[Baguette, ...]
    rows: Mapping[str, int]


def walk_baguettes(hands: Iterable[CountedHand]) -> BaguetteCount:
    """Each hand without being declarer adds one to a seated person's row, being declarer sets it to 0, and a hand that
    did not seat a person leaves it alone; every `GAMES_IN_A_BAGUETTE` in a row earn a Baguette.
    """
    rows: dict[str, int] = {}
    baguettes: list[Baguette] = []
    for index, hand in enumerate(hands):
        for person in hand.seated:
            if person == hand.declarer:
                rows[person] = 0
                continue
            rows[person] = rows.get(person, 0) + 1
            if rows[person] % GAMES_IN_A_BAGUETTE == 0:
                baguettes.append(Baguette(index, person))
    return BaguetteCount(tuple(baguettes), rows)
