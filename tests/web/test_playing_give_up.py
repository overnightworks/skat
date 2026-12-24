import pytest

from skat.engine.tricks import ALL_POINTS
from skat.web.playing import TABLE_GIVE_UP_SUFFIX
from tests.support.payload_cards import cards_in_text
from tests.web.support.playing import DECLARER_SEAT, card, cards, ending_of
from tests.web.support.skat import streams_of

pytestmark = pytest.mark.integration

# Middlehand declares; the known deal's first trick is S7 S9 D7, which he takes with S9 and leads the next.
FIRST_TRICK = cards("S7 S9 D7")
HERZ_HAND_LOST_AT_30 = {
    "won": False,
    "game_value": 30,
    "settled_value": 30,
    "score": -60,
    "multiplier": 3,
    "list_bonus": -50,
    "announcement_missed": False,
}


def give_up(table, headers=None, *, body=None):
    return table.act(TABLE_GIVE_UP_SUFFIX, headers, body=body)


class TestTheDeclarerGivesUp:
    def test_with_ten_cards_the_game_is_lost_at_once_and_the_hand_ends(self, herz_hand):
        answer = give_up(herz_hand)

        assert answer.status_code == 200, answer.text
        assert herz_hand.record.hand is None
        assert len(herz_hand.record.game_list) == 1
        result = answer.json()["result"]
        assert {key: result[key] for key in HERZ_HAND_LOST_AT_30} == HERZ_HAND_LOST_AT_30

    def test_with_nine_cards_after_a_trick_the_game_is_given_up_without_consent(self, herz_hand):
        herz_hand.played_out(FIRST_TRICK)

        assert give_up(herz_hand).status_code == 200

    def test_off_turn_mid_trick_the_open_trick_counts_nothing_for_the_declarer(self, table):
        table.declared_hand_game()
        table.accepted(card("CA"))
        table.accepted(card("SA"))

        answer = give_up(table)

        assert answer.status_code == 200, answer.text
        result = answer.json()["result"]
        assert result["declarer_points"] == 0
        assert result["opponents_points"] == ALL_POINTS

    def test_the_entry_is_stored_lost_and_the_gains_follow(self, herz_hand):
        result = give_up(herz_hand).json()["result"]

        assert herz_hand.result() == result
        assert result["won"] is False
        assert [gain["won"] for gain in result["gains"]] == [False, True, True]
        assert result["gains"][0]["gain"] < 0 < result["gains"][1]["gain"]

    def test_an_ouvert_declarers_open_cards_go_with_the_hand(self, table):
        table.declared_grand_ouvert()
        table.accepted(card("S7"))

        give_up(table)

        for headers in (table.watcher, *table.at.values()):
            assert cards_in_text(table.read_as(headers).text) == set()


class TestTheEnding:
    @pytest.fixture(params=[0, 1], ids=["ten-cards", "nine-cards"])
    def given_up(self, request, herz_hand):
        if request.param:
            herz_hand.played_out(FIRST_TRICK)
        return give_up(herz_hand)

    def test_the_answer_and_every_chair_and_the_watcher_read_the_declarer_as_the_seat_that_gave_up(
        self, herz_hand, given_up
    ):
        assert ending_of(given_up.json()["result"]) == ("given-up", DECLARER_SEAT)
        assert herz_hand.endings_in_every_view() == {("given-up", DECLARER_SEAT)}

    def test_the_stream_of_a_watcher_carries_the_two_fields(self, herz_hand):
        with streams_of(herz_hand.skat, herz_hand.table_id, [(herz_hand.watcher, None)]) as (watcher,):
            give_up(herz_hand)

            assert ending_of(next(watcher)["result"]) == ("given-up", DECLARER_SEAT)
