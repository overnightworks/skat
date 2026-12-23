"""Through the real /mcp front, a member's window tells it what its seat was shown: the deal with the dealer, every
seat's position, its own seat and its ten cards, the skat cards the taker took and put back, and the seat that took
each trick.
"""

import pytest

from skat.engine.cards import DECK
from skat.engine.deal import Position
from tests.support.played_game import DEALT, SEATING, SKAT_TEXT
from tests.web.support.agent import Agent, another_agent
from tests.web.support.playing import HERZ_GAME, three_pass
from tests.web.support.ramsch_stage import step
from tests.web.support.skat import AgentTable, issuer_skat
from tests.web.support.two_agents import TwoAgentsTable

pytestmark = pytest.mark.integration

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND

skat = pytest.fixture(name="skat")(issuer_skat)


POINTS_RAMSCH = {
    "occasion": "passed-in",
    "scoring": "points",
    "jungfrau": "doubles-loser",
    "durchmarsch": "wins-120",
    "pushing": {"rule": "jacks-stay"},
}


def lines_of(agent, table):
    return [line["text"] for line in agent.window(table.table_id)["entries"]]


class TestTheWindowTellsEachMemberWhatItWasShown:
    @pytest.mark.parametrize("position", [FOREHAND, MIDDLEHAND, REARHAND])
    def test_the_deal_line_names_the_dealer_every_position_the_own_seat_and_the_ten_dealt_cards_at_every_read(
        self, skat, agent, position
    ):
        table = AgentTable(skat, agent, position)
        skat.client.cookies.clear()
        seat, dealt = DEALT[position]
        expected = f"deals a new hand: {SEATING}; you are {seat} and hold {dealt}"

        first = lines_of(agent, table)[0]
        table.middlehand_bids()
        later = lines_of(agent, table)[0]

        assert (first, later) == (expected, expected)

    def test_another_members_deal_line_names_other_cards(self, skat, issuer):
        forehand, rearhand = Agent(skat, issuer, "first-agent"), another_agent(skat, issuer)
        table = TwoAgentsTable(skat, forehand, rearhand)

        deals = [lines_of(each, table)[0] for each in (forehand, rearhand)]

        assert deals == [
            f"deals a new hand: {SEATING}; you are {seat} and hold {dealt}"
            for seat, dealt in (DEALT[FOREHAND], DEALT[REARHAND])
        ]

    def test_a_take_and_a_put_back_name_no_card_in_the_window_of_a_member_that_is_not_the_taker(self, skat, issuer):
        forehand, rearhand = Agent(skat, issuer, "first-agent"), another_agent(skat, issuer)
        table = TwoAgentsTable(skat, forehand, rearhand)
        table.declared_after_putting_back(DECK[10:12])

        assert [lines_of(each, table)[-3:] for each in (forehand, rearhand)] == [
            ["takes the skat", "puts two cards back", "declares herz"]
        ] * 2

    def test_a_hand_passed_in_names_the_seats_but_no_cards_in_its_deal_line(self, skat, agent):
        table = AgentTable(skat, agent, FOREHAND)
        three_pass(table)
        seat, _ = DEALT[FOREHAND]

        assert lines_of(agent, table)[0] == f"deals a new hand: {SEATING}; you are {seat}"

    def test_a_declarer_that_is_an_agent_reads_both_in_its_own_window(self, agent, middlehand_auction):
        middlehand_auction.declared_after_putting_back(DECK[30:32])

        assert lines_of(agent, middlehand_auction)[-3:] == [
            f"takes the skat: {SKAT_TEXT}",
            f"puts two cards back: {SKAT_TEXT}",
            "declares herz",
        ]

    def test_the_stage_before_a_ramsch_tells_its_taker_the_skat_taken_and_the_two_put_back(self, skat, agent):
        table = AgentTable(skat, agent, FOREHAND, options={"ramsch": POINTS_RAMSCH})
        three_pass(table)

        step(table, FOREHAND, "take")
        step(table, FOREHAND, "put-back", DECK[0:2])

        assert lines_of(agent, table)[-2:] == [
            f"takes the skat: {SKAT_TEXT}",
            "puts two cards back: kreuz seven, kreuz eight",
        ]

    def test_the_line_of_the_card_that_completes_a_trick_names_the_seat_that_took_it(self, agent, forehand_table):
        assert not agent.play(forehand_table, HERZ_GAME[0]).is_error
        forehand_table.accepted(HERZ_GAME[1])
        forehand_table.accepted(HERZ_GAME[2])

        assert lines_of(agent, forehand_table)[-3:] == [
            "plays pik seven",
            "plays pik nine",
            "plays karo seven and seat 1 takes the trick",
        ]
