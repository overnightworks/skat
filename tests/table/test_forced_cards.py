"""An agent's chair plays the one card it may play, and only then: a person's chair, a choice, an open request and a
hand that waits for a sitter all leave the hand where it stands.
"""

from dataclasses import replace

import pytest

from skat.engine.deal import seats_from
from skat.table.forced_cards import run_forced_cards
from skat.table.hand_state import game_of
from skat.table.records import Decision, GiveUpAsked, Refusal, TableRecord
from tests.support.played_game import (
    a_whole_game,
    before_the_last_card,
    declared_herz_hand,
    table_in,
    with_agents,
)

ALL_SEATS = (1, 2, 3)
HAND_ENDED_AFTER = "the hand ended and left no cards behind"


def turn_seat_of(table: TableRecord) -> int:
    state = game_of(table)
    assert state is not None
    assert table.dealer is not None
    return seats_from(table.dealer)[state.turn]


def with_the_last_trick_left(cards_left: int, agent_seats: tuple[int, ...]) -> TableRecord:
    declared = table_in(declared_herz_hand())
    plays = a_whole_game(declared)
    played = replace(declared, progress=replace(declared.progress, plays=plays[:-cards_left]))
    return with_agents(played, *agent_seats)


def test_an_agent_on_turn_with_one_legal_card_plays_it() -> None:
    table, _ = before_the_last_card(table_in(declared_herz_hand()))
    turn = turn_seat_of(table)

    decided = run_forced_cards(Decision(with_agents(table, turn)))

    assert decided.refusal is None
    assert decided.table.hand is None, HAND_ENDED_AFTER
    assert len(decided.table.game_list) == 1


def test_three_agents_play_the_last_trick_to_the_end_of_the_hand() -> None:
    decided = run_forced_cards(Decision(with_the_last_trick_left(3, ALL_SEATS)))

    assert decided.table.hand is None, HAND_ENDED_AFTER
    assert len(decided.table.game_list) == 1


def test_the_chain_ends_at_a_person_s_turn() -> None:
    table = with_the_last_trick_left(3, ())
    agent_on_turn = with_agents(table, turn_seat_of(table))

    decided = run_forced_cards(Decision(agent_on_turn))

    assert decided.table.hand is not None
    assert len(decided.table.progress.plays) == len(table.progress.plays) + 1


def with_a_request_waiting() -> TableRecord:
    table = with_the_last_trick_left(1, ALL_SEATS)
    declarer = game_of(table).declared.declarer
    return replace(table, progress=replace(table.progress, give_up=GiveUpAsked(declarer, claim=None)))


def with_a_chair_waiting_for_a_sitter() -> TableRecord:
    table = with_the_last_trick_left(1, ALL_SEATS)
    turn = turn_seat_of(table)
    other = next(seat for seat in ALL_SEATS if seat != turn)
    return replace(table, chairs=tuple(replace(c, occupant=None) if c.seat == other else c for c in table.chairs))


@pytest.mark.parametrize(
    ("scene", "table"),
    [
        pytest.param(
            "a person's chair", before_the_last_card(table_in(declared_herz_hand()))[0], id="a-persons-chair-waits"
        ),
        pytest.param("an agent with a choice", with_the_last_trick_left(30, ALL_SEATS), id="a-choice-waits"),
        pytest.param("an open request", with_a_request_waiting(), id="a-request-waits"),
        pytest.param("a chair open for a sitter", with_a_chair_waiting_for_a_sitter(), id="a-sitter-is-awaited"),
    ],
)
def test_nobody_is_forced_where_the_chair_is_a_person_s_or_the_agent_may_choose(scene: str, table: TableRecord) -> None:
    decided = run_forced_cards(Decision(table))

    assert decided.table == table, scene


def test_a_refusal_is_left_as_it_is() -> None:
    table = with_the_last_trick_left(1, ALL_SEATS)
    refused = Decision(table, Refusal.WRONG_PHASE)

    assert run_forced_cards(refused) is refused
