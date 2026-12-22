"""The scenes in which a seated agent's table asks it something, and the arguments each tool takes from its ask."""

import itertools
from dataclasses import replace

from skat.engine.bidding import VALID_BIDS
from skat.engine.deal import Position
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.table.records import Series, TableOptions
from skat.web.auction import TABLE_AUCTION_HOLD_SUFFIX
from skat.web.declaration_tokens import AnnouncementToken
from skat.web.mcp import (
    AGREE_TO_END_SERIES_TOOL,
    AGREE_TO_GIVE_UP_TOOL,
    AUCTION_BID_TOOL,
    AUCTION_HOLD_TOOL,
    AUCTION_PASS_TOOL,
    AUCTION_PLAY_TOOL,
    CONTINUE_AFTER_RESULT_TOOL,
    DECLARE_GAME_TOOL,
    DECLINE_GIVE_UP_TOOL,
    PLAY_CARD_TOOL,
    PUT_BACK_CARDS_TOOL,
    RAMSCH_DECLARE_GRAND_HAND_TOOL,
    RAMSCH_PUSH_SKAT_TOOL,
    RAMSCH_PUT_BACK_CARDS_TOOL,
    RAMSCH_TAKE_SKAT_TOOL,
    REFUSE_TO_END_SERIES_TOOL,
    SAY_KONTRA_TOOL,
    SAY_NO_WORD_TOOL,
    START_NEW_SERIES_TOOL,
    STOP_PLAYING_TOOL,
    TAKE_SKAT_TOOL,
)
from skat.web.playing import TABLE_GIVE_UP_AGREE_SUFFIX, TABLE_GIVE_UP_SUFFIX
from skat.web.series_end import TABLE_SERIES_END_AGREE_SUFFIX
from tests.support.played_game import after_the_first_game
from tests.web.support.agent import person_passes, person_posts, person_steps
from tests.web.support.open_play import asked_to_play_open
from tests.web.support.playing import HERZ_GAME
from tests.web.support.ramsch_stage import GRAND_HAND_ALLOWED, PUSHING, at_the_agents_turn_in_the_stage
from tests.web.support.shortening import shortens
from tests.web.support.skat import AgentTable

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND

# The give-up options: refusing costs Schneider, and also where the partner must agree before the declarer is asked.
REFUSING_COSTS_SCHNEIDER = {"give_up": {"refusing_costs_schneider": True}}
PARTNER_MUST_AGREE_TOO = {"give_up": {"refusing_costs_schneider": True, "partner_agrees": True}}

_COMMANDS = itertools.count(1)


def fresh_command_id():
    return f"agent-ask-{next(_COMMANDS):04d}"


def _version(ask):
    return {"version": ask["version"]}


def _cards_to_put_back(ask):
    return {**_version(ask), "cards": ask["put_back_cards"][:2]}


def _declaration(ask):
    """The plain Herz game, as a Hand game where the ask says `hand`."""
    return {
        **_version(ask),
        "game": "herz",
        "hand": ask["declaring"]["hand"],
        "ouvert": False,
        "announcement": "none",
    }


# What each tool takes from the ask that names it: the version where it takes one and the choice the ask holds.
ARGUMENTS = {
    AUCTION_BID_TOOL: lambda ask: {**_version(ask), "value": ask["next_bid"]},
    AUCTION_HOLD_TOOL: _version,
    AUCTION_PASS_TOOL: _version,
    AUCTION_PLAY_TOOL: _version,
    TAKE_SKAT_TOOL: _version,
    PUT_BACK_CARDS_TOOL: _cards_to_put_back,
    DECLARE_GAME_TOOL: _declaration,
    RAMSCH_TAKE_SKAT_TOOL: _version,
    RAMSCH_PUSH_SKAT_TOOL: _version,
    RAMSCH_PUT_BACK_CARDS_TOOL: _cards_to_put_back,
    RAMSCH_DECLARE_GRAND_HAND_TOOL: _version,
    PLAY_CARD_TOOL: lambda ask: {**_version(ask), **ask["legal_cards"][0]},
    SAY_KONTRA_TOOL: lambda ask: {**_version(ask), "word": ask["word"]},
    SAY_NO_WORD_TOOL: _version,
    AGREE_TO_GIVE_UP_TOOL: _version,
    DECLINE_GIVE_UP_TOOL: _version,
    AGREE_TO_END_SERIES_TOOL: lambda ask: {},
    REFUSE_TO_END_SERIES_TOOL: lambda ask: {},
    CONTINUE_AFTER_RESULT_TOOL: lambda ask: {"series": ask["series"], "ordinal": ask["ordinal"]},
    START_NEW_SERIES_TOOL: lambda ask: {"series": ask["series"], "settings": ask["settings"]},
    STOP_PLAYING_TOOL: lambda ask: {},
}


def answers(agent, table_id, view, tool=None, **chosen):
    """The agent calls `tool`, the first the ask names unless told, with the arguments the ask gives it and `chosen`
    over them.
    """
    ask = view["state"]
    named = tool or ask["tools"][0]
    assert named in ask["tools"], ask
    return agent.call(named, table_id=table_id, command_id=fresh_command_id(), **{**ARGUMENTS[named](ask), **chosen})


def after_a_game(table, *, series_deals=1, ready=()):
    """The table the agent sits at, a game played out and the hand over, in the series of 36 games at its deal."""
    table.declared_hand_game()
    record = after_the_first_game(table.record, *ready)
    table.skat.store.tables[table.table_id] = replace(record, series=Series(36, series_deals))
    table.skat.client.cookies.clear()
    return table


def with_kontra(skat, agent, position, deadline=KontraDeadline.OWN_CARD):
    """A table with Kontra, its words ending at `deadline`, where the agent holds the chair of `position`."""
    table = AgentTable(skat, agent, position)
    options = KontraOptions(KontraSayer.ANY_OPPONENT, KontraReach.KONTRA_RE, deadline)
    record = skat.store.tables[table.table_id]
    skat.store.tables[table.table_id] = replace(record, options=TableOptions(kontra=options))
    skat.client.cookies.clear()
    return table


def _table_of(skat, agent, position, options=None):
    table = AgentTable(skat, agent, position, options)
    skat.client.cookies.clear()
    return table


def a_bid_is_due(skat, agent):
    return _table_of(skat, agent, MIDDLEHAND)


def a_bid_is_due_above_every_value(skat, agent):
    """The auction at its highest bid, which the forehand holds and the agent at the middlehand chair may not raise."""
    table = _table_of(skat, agent, MIDDLEHAND)
    for value in VALID_BIDS:
        assert not agent.take_step(AUCTION_BID_TOOL, table, command_id=fresh_command_id(), value=value).is_error
        person_steps(table, FOREHAND, TABLE_AUCTION_HOLD_SUFFIX)
    return table


def a_bid_is_answered(skat, agent):
    table = _table_of(skat, agent, FOREHAND)
    table.middlehand_bids()
    return table


def a_game_is_played_by_the_forehand(skat, agent):
    table = _table_of(skat, agent, FOREHAND)
    table.passes(MIDDLEHAND)
    table.passes(REARHAND)
    return table


def the_skat_is_chosen(skat, agent):
    table = _table_of(skat, agent, MIDDLEHAND)
    assert not agent.take_step(AUCTION_BID_TOOL, table, command_id=fresh_command_id(), value=18).is_error
    person_passes(table, FOREHAND)
    person_passes(table, REARHAND)
    return table


def the_cards_are_put_back(skat, agent):
    table = the_skat_is_chosen(skat, agent)
    assert not agent.take_step(TAKE_SKAT_TOOL, table, command_id=fresh_command_id()).is_error
    return table


def the_game_is_declared(skat, agent):
    table = the_cards_are_put_back(skat, agent)
    cards = agent.view(table.table_id)["state"]["put_back_cards"][:2]
    put_back = agent.take_step(PUT_BACK_CARDS_TOOL, table, command_id=fresh_command_id(), cards=cards)
    assert not put_back.is_error
    return table


def a_card_is_due(skat, agent):
    table = _table_of(skat, agent, MIDDLEHAND)
    table.declared_hand_game()
    table.accepted(HERZ_GAME[0])
    return table


def the_agent_leads_against_a_grand_ouvert(skat, agent):
    table = _table_of(skat, agent, FOREHAND)
    table.declared_grand_ouvert()
    return table


def a_give_up_is_asked(skat, agent):
    table = _table_of(skat, agent, FOREHAND)
    table.declared_hand_game()
    table.played_out(HERZ_GAME[:4])
    assert table.act(TABLE_GIVE_UP_SUFFIX).status_code == 200
    return table


def a_give_up_offer_is_asked(skat, agent):
    """The forehand gives up at a table where refusing costs Schneider, an offer to the agent, the declarer."""
    table = _table_of(skat, agent, MIDDLEHAND, REFUSING_COSTS_SCHNEIDER)
    table.declared_hand_game()
    assert table.act(TABLE_GIVE_UP_SUFFIX, table.at[FOREHAND]).status_code == 200
    return table


def a_give_up_waits_for_the_partners_yes(skat, agent, position):
    """The forehand gives up at a table where the partner must agree too, the agent at `position`: at the rearhand
    chair it is asked the plain give-up, at the declarer's chair the offer once the partner has said yes.
    """
    table = _table_of(skat, agent, position, PARTNER_MUST_AGREE_TOO)
    table.declared_hand_game()
    assert table.act(TABLE_GIVE_UP_SUFFIX, table.at[FOREHAND]).status_code == 200
    if position is MIDDLEHAND:
        assert table.act(TABLE_GIVE_UP_AGREE_SUFFIX, table.at[REARHAND]).status_code == 200
    return table


def a_kontra_word_is_open(skat, agent):
    table = with_kontra(skat, agent, REARHAND)
    table.declared_hand_game()
    return table


def the_first_card_waits_for_the_agents_word(skat, agent):
    """The agent leads, and the first card waits for its word and the rearhand's."""
    table = with_kontra(skat, agent, FOREHAND, KontraDeadline.FIRST_CARD)
    table.declared_hand_game()
    return table


def a_kontra_word_is_open_before_the_first_card(skat, agent):
    """The forehand leads, and the first card waits for the agent's word and the forehand's."""
    table = with_kontra(skat, agent, REARHAND, KontraDeadline.FIRST_CARD)
    table.declared_hand_game()
    return table


def the_first_card_waits_for_another_seats_word(skat, agent):
    """The agent leads and has declined its word, so the first card waits for the rearhand alone."""
    table = the_first_card_waits_for_the_agents_word(skat, agent)
    assert not agent.take_step(SAY_NO_WORD_TOOL, table, command_id=fresh_command_id()).is_error
    return table


def a_shortening_is_asked(skat, agent):
    """The declarer's shortening to the level of Schneider asks the agent, the opponent who is not on turn."""
    table = _table_of(skat, agent, REARHAND)
    table.declared_hand_game()
    shortens(table, AnnouncementToken.SCHNEIDER)
    return table


def an_open_play_is_asked(skat, agent):
    """The forehand plays open at once, which the agent, the declarer, is asked to accept."""
    table = _table_of(skat, agent, MIDDLEHAND)
    table.declared_hand_game()
    asked_to_play_open(table, FOREHAND)
    return table


def the_ramsch_stage_asks(skat, agent):
    return at_the_agents_turn_in_the_stage(skat, agent, PUSHING)


def the_ramsch_stage_asks_with_the_grand_hand(skat, agent):
    return at_the_agents_turn_in_the_stage(skat, agent, GRAND_HAND_ALLOWED)


def the_ramsch_cards_are_put_back(skat, agent):
    table = the_ramsch_stage_asks(skat, agent)
    assert not agent.take_step(RAMSCH_TAKE_SKAT_TOOL, table, command_id=fresh_command_id()).is_error
    return table


def a_result_stands(skat, agent):
    return after_a_game(_table_of(skat, agent, FOREHAND))


def the_series_is_over(skat, agent):
    return after_a_game(_table_of(skat, agent, FOREHAND), series_deals=36)


def an_early_end_is_proposed(skat, agent):
    table = after_a_game(_table_of(skat, agent, FOREHAND), ready=(1, 2, 3))
    person_posts(table, TABLE_SERIES_END_AGREE_SUFFIX, MIDDLEHAND)
    return table
