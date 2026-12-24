from dataclasses import replace

import pytest

from skat.engine.bidding import Pass
from skat.engine.bock import BockOptions, BockOverlap, BockRounds, BockTrigger
from skat.engine.deal import Position
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschOptions, RamschPlayedOut, RamschScoring
from skat.engine.tricks import play_card
from skat.table.auction import apply_step
from skat.table.bock import BockView, bock_after, bock_view_of
from skat.table.hand_state import playing_of
from skat.table.records import (
    BaguetteOptions,
    HandProgress,
    RamschOccasion,
    RamschSetting,
    Series,
    TableOptions,
)
from tests.support.played_game import (
    a_passed_in_hand,
    a_ramsch_entry,
    an_entry,
    before_the_last_card,
    table_in,
)

PASSED_IN, TOTAL_ENDING_IN_00 = BockTrigger.PASSED_IN, BockTrigger.TOTAL_ENDING_IN_00
SEAT_ACCOUNTS = ("account-middlehand", "account-rearhand", "account-forehand")


A_RAMSCH = RamschPlayedOut(tricks=(), skat=())


def bock_table(
    triggers=(PASSED_IN,),
    *,
    rounds=(),
    series=None,
    game_list=(),
    overlap=BockOverlap.APPEND,
    occasion=None,
    ramsch_games=0,
):
    ramsch = (
        None
        if occasion is None
        else RamschSetting(
            occasion, RamschOptions(RamschScoring.POINTS, JungfrauRule.OFF, DurchmarschRule.WINS_120_FLAT)
        )
    )
    options = TableOptions(bock=BockOptions(frozenset(triggers), overlap), ramsch=ramsch)
    table = table_in(HandProgress(), options)
    return replace(table, bock=BockRounds(rounds, ramsch_games), series=series, game_list=game_list)


def entry(seat, *, won, score):
    """An entry of the table's three accounts whose declarer sits in `seat`."""
    return replace(an_entry(SEAT_ACCOUNTS), declarer_seat=seat, won=won, score=score)


def the_game_just_ended():
    """What the last card of a played game leaves: the engine's result for the table's declared game."""
    table, last = before_the_last_card(table_in(HandProgress()))
    state = playing_of(table)
    return play_card(state, last.position, last.card).state.result


class TestTheTotalEndingIn00:
    """Seat 1's total before this game, the entry this game writes, and whether seat 1's total now ends in 00."""

    @pytest.mark.parametrize(
        ("earlier", "this_game", "rounds"),
        [
            pytest.param(entry(1, won=True, score=150), entry(2, won=True, score=36), (), id="stays-at-200"),
            pytest.param(entry(1, won=True, score=140), entry(1, won=True, score=-30), (), id="190-to-210"),
            pytest.param(entry(1, won=True, score=0), entry(1, won=False, score=0), (), id="50-to-0"),
            pytest.param(entry(1, won=True, score=70), entry(1, won=True, score=30), (3,), id="120-to-200"),
        ],
    )
    def test_it_triggers_only_when_this_game_moved_a_total_to_a_non_zero_multiple_of_100(
        self, earlier, this_game, rounds
    ):
        table = bock_table((TOTAL_ENDING_IN_00,), game_list=(earlier,))

        assert bock_after(table, the_game_just_ended(), this_game) == BockRounds(rounds)


def baguette_table(total):
    """Eight hands nobody declared, one of them passed in, after which seat 1 stands at `total` and every chair has
    eight in a row.
    """
    first = a_ramsch_entry((total, 0, 0), SEAT_ACCOUNTS)
    game_list = (first, *(a_ramsch_entry((0, 0, 0), SEAT_ACCOUNTS) for _ in range(6)))
    table = bock_table((TOTAL_ENDING_IN_00,), game_list=game_list)
    return replace(
        table,
        options=replace(table.options, baguette=BaguetteOptions()),
        passed_in_hands=(a_passed_in_hand(after_game=1, accounts=SEAT_ACCOUNTS),),
    )


class TestTheTotalEndingIn00WithABaguette:
    """Seat 1 pays a Baguette of 50 in the ninth hand.

    In the played game it is also an opponent and gains 40; the third pass leaves it no opponent and gives it nothing.
    """

    @pytest.mark.parametrize(
        ("total", "rounds"),
        [
            pytest.param(60, (), id="60-to-50-past-100-triggers-nothing"),
            pytest.param(110, (3,), id="110-to-100-triggers"),
        ],
    )
    def test_it_compares_the_total_before_the_hand_with_the_one_after_its_points_and_baguette(self, total, rounds):
        this_game = entry(2, won=False, score=-72)

        assert bock_after(baguette_table(total), the_game_just_ended(), this_game) == BockRounds(rounds)

    def test_a_third_pass_that_books_a_baguette_sets_it_off(self):
        table = baguette_table(150)

        for position in (Position.MIDDLEHAND, Position.REARHAND, Position.FOREHAND):
            table = apply_step(table, Pass(position)).table

        assert table.bock == BockRounds((3,))


class TestARamschEnd:
    """The Ramsch is the hand all three passed: it uses up a Bock game and meets `passed-in`, with the total rule."""

    @pytest.mark.parametrize(
        ("triggers", "rounds", "series", "overlap", "expected"),
        [
            pytest.param((PASSED_IN,), (), None, BockOverlap.APPEND, (3,), id="starts-a-round"),
            pytest.param((PASSED_IN,), (2,), None, BockOverlap.APPEND, (1, 3), id="appends-after-the-pending-round"),
            pytest.param((PASSED_IN,), (2,), None, BockOverlap.MULTIPLY, (1, 3), id="starts-a-side-by-side-round"),
            pytest.param((PASSED_IN,), (2,), None, BockOverlap.IGNORE, (1,), id="starts-none-inside-a-round-at-ignore"),
            pytest.param((), (2,), None, BockOverlap.APPEND, (1,), id="passed-in-off-uses-the-game-up-only"),
            pytest.param((), (), None, BockOverlap.APPEND, (), id="passed-in-off-with-nothing-pending"),
            pytest.param(
                (PASSED_IN,), (2,), Series(6, 6), BockOverlap.APPEND, (), id="the-last-game-lets-rounds-lapse"
            ),
        ],
    )
    def test_it_uses_up_a_game_and_starts_a_round_only_when_passed_in_is_on(
        self, triggers, rounds, series, overlap, expected
    ):
        table = bock_table(triggers, rounds=rounds, series=series, overlap=overlap)

        assert bock_after(table, A_RAMSCH, a_ramsch_entry(seat_accounts=SEAT_ACCOUNTS)) == BockRounds(expected)

    @pytest.mark.parametrize(
        ("earlier", "scores", "rounds"),
        [
            pytest.param((), (-100, 0, 0), (3,), id="0-to-minus-100"),
            pytest.param((), (-47, 0, 0), (), id="0-to-minus-47"),
            pytest.param((entry(1, won=True, score=50),), (0, -47, 0), (), id="a-seat-the-ramsch-left-at-100"),
            pytest.param((entry(1, won=True, score=50),), (-100, 0, 0), (), id="a-seat-the-ramsch-took-from-100-to-0"),
        ],
    )
    def test_the_total_rule_reads_what_the_entry_changed(self, earlier, scores, rounds):
        table = bock_table((TOTAL_ENDING_IN_00,), game_list=earlier)

        assert bock_after(table, A_RAMSCH, a_ramsch_entry(scores, SEAT_ACCOUNTS)) == BockRounds(rounds)


class TestTheEndOfABockRound:
    @pytest.mark.parametrize(
        ("occasion", "rounds", "ramsch_games", "expected"),
        [
            pytest.param(RamschOccasion.BOCK_ROUNDS, (1,), 0, BockRounds((), 3), id="rounds-only-adds-three"),
            pytest.param(
                RamschOccasion.PASSED_IN_AND_BOCK_ROUNDS,
                (1,),
                2,
                BockRounds((), 5),
                id="both-adds-three-to-the-pending",
            ),
            pytest.param(
                RamschOccasion.BOCK_ROUNDS, (2,), 0, BockRounds((1,), 0), id="a-game-before-the-end-adds-none"
            ),
            pytest.param(RamschOccasion.PASSED_IN, (1,), 0, BockRounds(()), id="the-third-pass-alone-adds-none"),
            pytest.param(None, (1,), 0, BockRounds(()), id="a-table-without-ramsch-adds-none"),
            pytest.param(
                RamschOccasion.BOCK_ROUNDS, (1, 3), 0, BockRounds((3,), 3), id="append-ends-the-first-round-only"
            ),
        ],
    )
    def test_it_adds_three_ramsch_round_games_only_at_a_table_that_plays_them(
        self, occasion, rounds, ramsch_games, expected
    ):
        table = bock_table((), rounds=rounds, ramsch_games=ramsch_games, occasion=occasion)

        assert bock_after(table, A_RAMSCH, a_ramsch_entry(seat_accounts=SEAT_ACCOUNTS)) == expected


class TestTheViewOfThePendingGames:
    def test_nothing_pending_is_no_game_left_and_factor_1(self):
        assert bock_view_of(bock_table()) == BockView(games_left=0, factor=1)

    @pytest.mark.parametrize(
        ("series", "running", "games_left"),
        [
            pytest.param(Series(6, 5), True, 2, id="the-running-game-counts"),
            pytest.param(Series(6, 6), True, 1, id="the-last-game-running"),
            pytest.param(Series(6, 2), False, 3, id="the-series-reaches-further-than-the-round"),
        ],
    )
    def test_it_never_counts_a_game_the_series_will_not_deal(self, series, running, games_left):
        table = bock_table(rounds=(3,), series=series)
        table = table if running else replace(table, hand=None)

        assert bock_view_of(table).games_left == games_left
