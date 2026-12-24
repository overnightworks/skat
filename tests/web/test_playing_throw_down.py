from dataclasses import replace

import pytest

from skat.engine.cards import Rank
from skat.engine.deal import Position
from skat.engine.tricks import ALL_POINTS
from skat.web.playing import TABLE_THROW_DOWN_SUFFIX
from tests.support.payload_cards import FOREHAND_CARDS, KNOWN_DEAL, cards_in_text
from tests.web.support.playing import Table, card, ending_of, points_of_cards, shown, without_seat_names

pytestmark = pytest.mark.integration

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND
# The skat of the known deal is the Karo King and the Karo Ace.
SKAT_POINTS = 15
ALL_LEVELS = ["spiel", "hand", "schneider", "schwarz"]


def throw_down(table, position, *, body=None):
    return table.act(TABLE_THROW_DOWN_SUFFIX, table.at[position], body=body)


def result_of(table, position):
    answer = throw_down(table, position)
    assert answer.status_code == 200, answer.text
    return answer.json()["result"]


class TestTheEnding:
    @pytest.mark.parametrize(
        ("position", "seat"),
        [
            pytest.param(MIDDLEHAND, 1, id="the-declarer"),
            pytest.param(REARHAND, 2, id="the-opponent-in-seat-two"),
            pytest.param(FOREHAND, 3, id="the-opponent-in-seat-three"),
        ],
    )
    def test_the_answer_and_every_chair_and_the_watcher_read_the_seat_that_threw_down(self, herz_hand, position, seat):
        assert ending_of(result_of(herz_hand, position)) == ("thrown-down", seat)
        assert herz_hand.endings_in_every_view() == {("thrown-down", seat)}


class TestTheDeclarerThrowsDown:
    def test_with_ten_cards_the_skat_alone_is_his_and_the_game_is_lost_with_every_level(self, herz_hand):
        result = result_of(herz_hand, MIDDLEHAND)

        assert herz_hand.record.hand is None
        assert shown(
            result,
            "won",
            "declarer_points",
            "opponents_points",
            "levels",
            "game_value",
            "score",
            "multiplier",
            "list_bonus",
            "announcement_missed",
        ) == {
            "won": False,
            "declarer_points": SKAT_POINTS,
            "opponents_points": ALL_POINTS - SKAT_POINTS,
            "levels": ALL_LEVELS,
            "game_value": 50,
            "score": -100,
            "multiplier": 5,
            "list_bonus": -50,
            "announcement_missed": False,
        }


class TestAnOpponentThrowsDown:
    @pytest.mark.parametrize("position", [FOREHAND, REARHAND], ids=lambda position: position.name)
    def test_either_opponent_off_turn_in_the_middle_of_a_trick_ends_the_same_game(self, table, position):
        table.declared_hand_game()
        table.accepted(card("CA"))
        assert table.record.progress.plays

        result = result_of(table, position)

        assert (result["won"], result["declarer_points"], result["opponents_points"]) == (True, ALL_POINTS, 0)

    def test_the_skat_never_changes_the_answer(self, skat):
        swapped = sorted((each for each in FOREHAND_CARDS if each.rank is not Rank.JACK), key=lambda each: -each.points)
        other_skat = tuple(swapped[:2])
        assert points_of_cards(other_skat) != SKAT_POINTS
        other_forehand = tuple(each for each in FOREHAND_CARDS if each not in other_skat) + KNOWN_DEAL.skat
        results = []
        for deal in (
            KNOWN_DEAL,
            replace(KNOWN_DEAL, forehand=other_forehand, skat=other_skat),
        ):
            table = Table(skat)
            table.with_deal(deal)
            table.declared_hand_game()
            results.append(result_of(table, FOREHAND))

        assert without_seat_names(results[0]) == without_seat_names(results[1])


class TestWhatTheEndLeaves:
    def test_the_entry_is_stored_and_the_gains_follow(self, herz_hand):
        result = result_of(herz_hand, MIDDLEHAND)

        assert len(herz_hand.record.game_list) == 1
        assert herz_hand.result() == result
        assert [gain["won"] for gain in result["gains"]] == [False, True, True]
        assert result["gains"][0]["gain"] < 0 < result["gains"][1]["gain"]

    @pytest.mark.parametrize("position", [MIDDLEHAND, FOREHAND], ids=lambda position: position.name)
    def test_an_ouvert_declarers_cards_go_with_the_hand_and_every_viewer_reads_the_same_result(self, table, position):
        table.declared_grand_ouvert()
        table.accepted(card("S7"))

        result = result_of(table, position)

        for headers in (table.watcher, *table.at.values()):
            answer = table.read_as(headers)
            assert cards_in_text(answer.text) == set()
            assert answer.json()["result"] == result
