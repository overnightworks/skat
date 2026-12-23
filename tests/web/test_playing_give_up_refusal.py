"""At a table whose special rule makes refusing a give-up cost Schneider, an opponent's give-up is an offer only the
declarer answers: every viewer reads the offer and the level a refusal demands, a refusal raises that level for the
whole game, and the result and the list entry keep the announcement and carry the demand.
"""

import pytest

from skat.engine.deal import Position
from skat.web.declaration_tokens import AnnouncementToken
from skat.web.mcp import AGREE_TO_GIVE_UP_TOOL, DECLINE_GIVE_UP_TOOL
from skat.web.playing import TABLE_GIVE_UP_AGREE_SUFFIX, TABLE_GIVE_UP_DECLINE_SUFFIX, TABLE_GIVE_UP_SUFFIX
from tests.web.support import asks
from tests.web.support.asks import PARTNER_MUST_AGREE_TOO, REFUSING_COSTS_SCHNEIDER
from tests.web.support.giving_up import SEAT, agrees, declines, every_viewer_reads, gives_up, playing_as
from tests.web.support.playing import HERZ_GAME, Table, without_seat_names
from tests.web.support.series import entries_of
from tests.web.support.shortening import both_say_yes, shortens
from tests.web.support.skat import issuer_skat

pytestmark = pytest.mark.integration

skat = pytest.fixture(name="skat")(issuer_skat)

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND
DECLARER = MIDDLEHAND
NONE, SCHNEIDER, SCHWARZ = AnnouncementToken.NONE, AnnouncementToken.SCHNEIDER, AnnouncementToken.SCHWARZ


def offer_table(skat, options=REFUSING_COSTS_SCHNEIDER, **declared):
    """A Herz Hand of the middlehand, at a table with `options`."""
    table = Table(skat, options=options)
    table.declared_hand_game(**declared)
    return table


def announced_table(skat, announcement):
    """The same game at a table with no special rule, the level announced from the start."""
    return offer_table(skat, options=None, announcement=announcement)


def refuse(table, times=1):
    """The forehand and the rearhand give up in turn and the declarer refuses each offer."""
    for position in (FOREHAND, REARHAND)[:times]:
        gives_up(table, position)
        declines(table, DECLARER)
    return table


def offered(asking, demands, declined=None):
    return {"asking_seat": SEAT[asking], "declined_seat": declined, "refusal_demands": demands}


def valued(result):
    return {key: result[key] for key in ("won", "game_value", "settled_value", "score", "levels", "declarer_points")}


class TestAnOpponentsGiveUpIsAnOffer:
    def test_every_viewer_reads_who_asked_and_the_level_a_refusal_demands(self, skat):
        table = offer_table(skat)

        gives_up(table, FOREHAND)

        assert every_viewer_reads(table, "give_up") == [offered(FOREHAND, SCHNEIDER)] * 4

    def test_accepting_it_before_any_refusal_ends_the_game_as_the_give_up_does_without_the_special_rule(self, skat):
        table = offer_table(skat)
        isko_table = offer_table(skat, options=None)
        gives_up(table, FOREHAND)

        accepted = agrees(table, DECLARER).json()["result"]
        ended = gives_up(isko_table, FOREHAND).json()["result"]

        assert without_seat_names(accepted) == without_seat_names(ended)
        assert accepted["demanded"] == NONE
        assert table.result() == accepted

    def test_the_opponents_cannot_answer_it(self, skat):
        table = offer_table(skat)
        gives_up(table, FOREHAND)

        for suffix in (TABLE_GIVE_UP_AGREE_SUFFIX, TABLE_GIVE_UP_DECLINE_SUFFIX):
            table.refused_act(suffix, table.at[REARHAND], "not-declarer")

        assert every_viewer_reads(table, "give_up") == [offered(FOREHAND, SCHNEIDER)] * 4

    def test_with_schwarz_announced_the_give_up_ends_the_game_as_today(self, skat):
        table = offer_table(skat, announcement=SCHWARZ)

        ended = gives_up(table, FOREHAND).json()

        assert (ended["hand"], ended["result"]["demanded"]) == (None, NONE)


class TestARefusal:
    def test_the_game_goes_on_with_no_cards_shown_and_every_viewer_reads_the_demanded_level(self, skat):
        table = offer_table(skat)
        gives_up(table, FOREHAND)

        declines(table, DECLARER)

        assert every_viewer_reads(table, "give_up") == [None] * 4
        assert every_viewer_reads(table, "demanded") == [SCHNEIDER] * 4
        assert every_viewer_reads(table, "open_hands") == [[]] * 4
        assert playing_as(table, table.at[FOREHAND])["legal_cards"] != []

    def test_a_second_refusal_demands_schwarz_and_the_offer_before_it_says_so(self, skat):
        table = refuse(offer_table(skat))

        gives_up(table, REARHAND)
        offer_read = every_viewer_reads(table, "give_up")
        declines(table, DECLARER)

        assert offer_read == [offered(REARHAND, SCHWARZ)] * 4
        assert every_viewer_reads(table, "demanded") == [SCHWARZ] * 4

    def test_with_schwarz_demanded_a_give_up_ends_the_game_won_at_schwarz_as_announced(self, skat):
        table = refuse(offer_table(skat), times=2)
        schwarz_announced = announced_table(skat, SCHWARZ)

        ended = gives_up(table, FOREHAND).json()
        as_announced = gives_up(schwarz_announced, FOREHAND).json()["result"]

        assert ended["hand"] is None
        assert ended["result"]["won"] is True
        assert (ended["result"]["demanded"], ended["result"]["announcement"]) == (SCHWARZ, NONE)
        assert valued(ended["result"]) == valued(as_announced)

    def test_the_demand_stays_while_cards_are_played(self, skat):
        table = refuse(offer_table(skat))

        table.played_out(HERZ_GAME[:3])

        assert every_viewer_reads(table, "demanded") == [SCHNEIDER] * 4


class TestThePartnersYesComesFirst:
    def test_he_reads_no_demand_and_after_his_yes_every_viewer_reads_the_offer(self, skat):
        table = offer_table(skat, options=PARTNER_MUST_AGREE_TOO)

        gives_up(table, FOREHAND)
        asked = every_viewer_reads(table, "give_up")
        agrees(table, REARHAND)

        assert asked == [offered(FOREHAND, None)] * 4
        assert every_viewer_reads(table, "give_up") == [offered(FOREHAND, SCHNEIDER)] * 4


class TestTheResultAndTheListAfterARefusal:
    def test_a_give_up_accepted_after_a_refusal_wins_at_the_demanded_level_as_announced(self, skat):
        table = refuse(offer_table(skat))
        gives_up(table, REARHAND)
        schneider_announced = announced_table(skat, SCHNEIDER)

        accepted = agrees(table, DECLARER).json()["result"]
        ended = gives_up(schneider_announced, FOREHAND).json()["result"]

        assert (accepted["announcement"], accepted["demanded"]) == (NONE, SCHNEIDER)
        assert valued(accepted) == valued(ended)
        assert "schneider_announced" in accepted["levels"]

    def test_the_list_entry_keeps_the_announcement_and_carries_the_demand_its_levels_read(self, skat):
        table = refuse(offer_table(skat))
        gives_up(table, REARHAND)
        agrees(table, DECLARER)
        schneider_announced = announced_table(skat, SCHNEIDER)
        gives_up(schneider_announced, FOREHAND)

        (entry,) = entries_of(skat, table)
        (announced_entry,) = entries_of(skat, schneider_announced)

        assert (entry["announcement"], entry["demanded"]) == (NONE, SCHNEIDER)
        assert (announced_entry["announcement"], announced_entry["demanded"]) == (SCHNEIDER, NONE)
        assert (entry["levels"], entry["score"]) == (announced_entry["levels"], announced_entry["score"])

    def test_an_entry_of_a_game_without_a_refusal_has_no_demand(self, skat):
        table = offer_table(skat)
        gives_up(table, FOREHAND)
        agrees(table, DECLARER)

        assert [entry["demanded"] for entry in entries_of(skat, table)] == [NONE]

    def test_a_shortening_below_the_demand_is_taken_and_lifted_to_it(self, skat):
        table = refuse(offer_table(skat))
        schneider_announced = announced_table(skat, SCHNEIDER)

        shortens(table)
        shortened = both_say_yes(table)
        shortens(schneider_announced)
        shortened_as_announced = both_say_yes(schneider_announced)

        assert shortened["demanded"] == SCHNEIDER
        assert entries_of(skat, table)[0]["demanded"] == SCHNEIDER
        assert valued(shortened) == valued(shortened_as_announced)


class TestAChairChangeDuringAnOffer:
    def test_the_askers_leaving_withdraws_it(self, skat):
        table = offer_table(skat)
        gives_up(table, FOREHAND)

        assert skat.stand(table.at[FOREHAND], table.table_id).status_code == 200

        assert playing_as(table, table.watcher)["give_up"] is None

    def test_any_other_chairs_leaving_keeps_it(self, skat):
        table = offer_table(skat)
        gives_up(table, FOREHAND)

        assert skat.stand(table.at[REARHAND], table.table_id).status_code == 200

        assert playing_as(table, table.watcher)["give_up"] == offered(FOREHAND, SCHNEIDER)


class TestAnAgentDeclarerAnswersTheOffer:
    def test_its_yes_ends_the_game_and_the_entry_carries_no_demand(self, skat, agent):
        table = asks.a_give_up_offer_is_asked(skat, agent)

        view = agent.view(table.table_id)
        answered = asks.answers(agent, table.table_id, view, AGREE_TO_GIVE_UP_TOOL)

        assert answered.is_error is False, answered.text
        assert (table.record.hand, len(table.record.game_list)) == (None, 1)
        assert entries_of(skat, table)[0]["demanded"] == NONE

    def test_its_no_plays_on_and_the_next_offer_demands_schwarz(self, skat, agent):
        table = asks.a_give_up_offer_is_asked(skat, agent)

        declined = asks.answers(agent, table.table_id, agent.view(table.table_id), DECLINE_GIVE_UP_TOOL)
        table.act(TABLE_GIVE_UP_SUFFIX, table.at[REARHAND])
        next_offer = agent.view(table.table_id)["state"]["request"]

        assert declined.is_error is False, declined.text
        assert next_offer == {"kind": "give_up_offer", "seat": SEAT[REARHAND], "refusal_demands": SCHWARZ}

    def test_after_its_no_the_game_goes_on_with_its_next_card_ask(self, skat, agent):
        table = asks.a_give_up_offer_is_asked(skat, agent)
        asks.answers(agent, table.table_id, agent.view(table.table_id), DECLINE_GIVE_UP_TOOL)

        table.accepted(HERZ_GAME[0])
        ask = agent.view(table.table_id)["state"]

        assert (ask["case"], "request" in ask, ask["legal_cards"] != []) == ("turn", False, True)
        assert every_viewer_reads(table, "demanded") == [SCHNEIDER] * 4


class TestAnAgentPartner:
    def test_it_is_asked_the_plain_give_up_and_its_yes_makes_the_offer_every_viewer_reads(self, skat, agent):
        table = asks.a_give_up_waits_for_the_partners_yes(skat, agent, REARHAND)

        view = agent.view(table.table_id)
        answered = asks.answers(agent, table.table_id, view, AGREE_TO_GIVE_UP_TOOL)

        assert view["state"]["request"] == {"kind": "give_up", "seat": SEAT[FOREHAND]}
        assert answered.is_error is False, answered.text
        assert every_viewer_reads(table, "give_up") == [offered(FOREHAND, SCHNEIDER)] * 4


class TestTheDeclarersAskAfterThePartnersYes:
    def test_it_names_the_offer(self, skat, agent):
        table = asks.a_give_up_waits_for_the_partners_yes(skat, agent, MIDDLEHAND)

        request = agent.view(table.table_id)["state"]["request"]

        assert request == {"kind": "give_up_offer", "seat": SEAT[FOREHAND], "refusal_demands": SCHNEIDER}
