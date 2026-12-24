from itertools import groupby

import pytest
from hypothesis import given
from hypothesis import strategies as st

from skat.engine.baguette import Baguette, CountedHand, walk_baguettes

SEATED = ("anna", "ben", "cleo")
# Anna's hands, one letter each: nobody declares, she declares, ben declares, she is away.
NOBODY, SHE, ANOTHER, AWAY = ".", "a", "b", "-"
DECLARER_OF = {NOBODY: None, SHE: "anna", ANOTHER: "ben", AWAY: None}


def hand_of(letter):
    seated = ("dora", "ben", "cleo") if letter == AWAY else SEATED
    return CountedHand(seated, DECLARER_OF[letter])


def annas(count):
    return [booked.hand for booked in count.baguettes if booked.person == "anna"]


@pytest.mark.parametrize(
    ("hands", "earned_at", "row"),
    [
        pytest.param(NOBODY * 8, [], 8, id="eight-in-a-row-earn-none"),
        pytest.param(NOBODY * 9, [8], 9, id="the-ninth-earns-one"),
        pytest.param(NOBODY * 17, [8], 17, id="seventeen-earn-one"),
        pytest.param(NOBODY * 18, [8, 17], 18, id="the-eighteenth-earns-the-second"),
        pytest.param(NOBODY * 8 + SHE + NOBODY * 8, [], 8, id="being-declarer-starts-again"),
        pytest.param(ANOTHER * 9, [8], 9, id="anothers-game-counts"),
        pytest.param(NOBODY * 5 + AWAY * 3 + NOBODY * 4, [11], 9, id="a-hand-away-neither-counts-nor-resets"),
        pytest.param(AWAY * 3 + NOBODY * 9, [11], 9, id="a-newcomer-starts-at-the-first-hand-that-seats-them"),
    ],
)
def test_nine_hands_in_a_row_without_being_declarer_earn_a_baguette(hands, earned_at, row):
    count = walk_baguettes(tuple(map(hand_of, hands)))

    assert (annas(count), count.rows["anna"]) == (earned_at, row)


def test_a_hand_without_a_declarer_counts_for_all_three_seated():
    count = walk_baguettes((CountedHand(SEATED, None),) * 9)

    assert count.baguettes == tuple(Baguette(8, person) for person in SEATED)


@given(st.lists(st.booleans(), max_size=60))
def test_a_person_earns_one_baguette_for_every_nine_of_each_unbroken_stretch(declares):
    count = walk_baguettes(tuple(CountedHand(SEATED, "anna" if each else None) for each in declares))

    stretches = (len(list(stretch)) for declared, stretch in groupby(declares) if not declared)

    assert len(annas(count)) == sum(length // 9 for length in stretches)
