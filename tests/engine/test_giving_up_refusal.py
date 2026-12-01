from dataclasses import replace

import pytest

from skat.engine.cards import Card, Rank, Suit
from skat.engine.declaration import Announcement
from skat.engine.games import GameKind
from skat.engine.giving_up import (
    give_up,
    give_up_is_an_offer,
    opponent_gives_up,
    opponent_plays_open,
    refuse_give_up,
    shorten,
    throw_down,
)
from skat.engine.score import Settlement, settle
from skat.engine.tricks import Ending, PlayedOut, Playing, PlayRefusal
from skat.engine.value import value_of
from tests.support.playing_scenes import (
    FOREHAND,
    JACKS,
    KARO,
    MIDDLEHAND,
    demanding,
    first_accepted,
    holding,
    scenario,
    started,
)

SCHNEIDER, SCHWARZ, NONE = Announcement.SCHNEIDER, Announcement.SCHWARZ, Announcement.NONE
GRAND_MIT_2 = {"kind": GameKind.GRAND, "bid": 18, "jacks": JACKS[:2]}
KARO_18 = {"kind": KARO, "bid": 18}
SCHNEIDER_ANNOUNCED = {**KARO_18, "hand": True, "announcement": SCHNEIDER}
SCHWARZ_ANNOUNCED = {**KARO_18, "hand": True, "announcement": SCHWARZ}
DECLARER_WON_64 = ((FOREHAND, 32), (FOREHAND, 32))
OPPONENTS_WON_64 = ((MIDDLEHAND, 32), (MIDDLEHAND, 32))
OPPONENTS_HAVE_31 = ((MIDDLEHAND, 31),)
OPPONENTS_TOOK_A_TRICK = ((MIDDLEHAND, 0),)
SCHNEIDER_MISSED = ((FOREHAND, 32), (FOREHAND, 30), (MIDDLEHAND, 31))
TENTH_TRICK_TAKEN = (*SCHNEIDER_MISSED, *((MIDDLEHAND, 0),) * 7)


def accepted(state: Playing) -> Settlement:
    assert state.result is not None
    return settle(state.result, state.declared.bid)


def offered(state: Playing) -> bool:
    return give_up_is_an_offer(state, refusing_costs_schneider=True)


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(scenario(**KARO_18), id="a suit game"),
        pytest.param(scenario(**GRAND_MIT_2), id="a Grand game"),
        pytest.param(scenario(**KARO_18, hand=True), id="a Hand game"),
        pytest.param(scenario(**KARO_18, taken=DECLARER_WON_64), id="a game the declarer has already won"),
        pytest.param(scenario(**SCHNEIDER_ANNOUNCED), id="a game announced Schneider, whose next level is Schwarz"),
        pytest.param(demanding(scenario(**KARO_18), SCHNEIDER), id="a game after one refusal, again"),
    ],
)
def test_an_opponents_give_up_is_an_offer_while_a_next_level_can_be_reached(state: Playing) -> None:
    assert offered(state)


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(scenario(GameKind.NULL, 23, jacks=()), id="in Null"),
        pytest.param(scenario(**KARO_18, taken=OPPONENTS_WON_64), id="in a game already lost"),
        pytest.param(scenario(**KARO_18, taken=OPPONENTS_HAVE_31), id="when the opponents put Schneider out of reach"),
        pytest.param(
            scenario(**SCHNEIDER_ANNOUNCED, taken=OPPONENTS_TOOK_A_TRICK),
            id="when the opponents put Schwarz out of reach",
        ),
        pytest.param(scenario(**SCHWARZ_ANNOUNCED), id="with Schwarz announced"),
        pytest.param(demanding(scenario(**KARO_18), SCHWARZ), id="with Schwarz demanded"),
    ],
)
def test_where_no_next_level_is_open_the_give_up_is_no_offer_and_a_refusal_changes_nothing(state: Playing) -> None:
    assert not offered(state)
    outcome = refuse_give_up(state, refusing_costs_schneider=True)
    assert outcome.refusal is PlayRefusal.CLAIM_OUT_OF_REACH
    assert outcome.state == state


def test_a_give_up_is_no_offer_and_no_refusal_with_the_variant_off() -> None:
    state = scenario(**KARO_18)
    assert not give_up_is_an_offer(state)
    outcome = refuse_give_up(state)
    assert outcome.refusal is PlayRefusal.CLAIM_OUT_OF_REACH
    assert outcome.state == state


def test_a_give_up_in_a_game_that_is_over_is_no_offer_and_a_refusal_answers_over() -> None:
    over = opponent_gives_up(scenario(**KARO_18)).state
    assert not offered(over)
    assert refuse_give_up(over, refusing_costs_schneider=True).refusal is PlayRefusal.OVER


def test_accepting_before_any_refusal_ends_the_game_as_a_give_up_does_today() -> None:
    state = opponent_gives_up(scenario(**KARO_18)).state
    assert state.result is not None
    assert state.result.ending is Ending.CONCEDED
    assert accepted(state) == Settlement(won=True, value=18, score=18)


@pytest.mark.parametrize(
    ("state", "demanded"),
    [
        pytest.param(scenario(**KARO_18), SCHNEIDER, id="from no announcement Schneider is demanded"),
        pytest.param(
            scenario(**SCHNEIDER_ANNOUNCED), SCHWARZ, id="with Schneider announced Schwarz is demanded at once"
        ),
        pytest.param(
            demanding(scenario(**KARO_18), SCHNEIDER), SCHWARZ, id="after a demand the next level is demanded"
        ),
    ],
)
def test_each_refusal_raises_the_demanded_level_one_step_and_changes_nothing_else(
    state: Playing, demanded: Announcement
) -> None:
    outcome = refuse_give_up(state, refusing_costs_schneider=True)
    assert outcome.refusal is None
    assert outcome.state.demanded is demanded
    assert replace(outcome.state, demanded=state.demanded) == state


def test_the_demand_is_stored_beside_the_declaration_and_the_claim_of_a_shortening() -> None:
    state = scenario(**KARO_18)
    refused = refuse_give_up(state, refusing_costs_schneider=True).state
    assert refused.declared == state.declared
    shortened = shorten(refused, all_agreed=True).state.result
    assert shortened is not None
    assert (shortened.claimed, shortened.demanded) == (NONE, SCHNEIDER)
    assert (state.demanded, PlayedOut(state.declared, ()).demanded) == (NONE, NONE)


def test_a_card_played_after_a_refusal_keeps_the_demand() -> None:
    refused = demanding(started(KARO), SCHNEIDER)
    assert first_accepted(refused).demanded is SCHNEIDER


@pytest.mark.parametrize(
    ("demand", "won"),
    [
        pytest.param(NONE, True, id="without a demand the game is won"),
        pytest.param(SCHNEIDER, False, id="after a refusal it is lost"),
    ],
)
@pytest.mark.parametrize(
    "ends",
    [
        pytest.param(lambda state: opponent_gives_up(state).state.result, id="by a later give-up"),
        pytest.param(lambda state: give_up(state, consented=True).state.result, id="by the declarer's own give-up"),
        pytest.param(lambda state: throw_down(state, MIDDLEHAND).state.result, id="by the opponents throwing down"),
        pytest.param(lambda state: throw_down(state, FOREHAND).state.result, id="by the declarer throwing down"),
        pytest.param(lambda state: shorten(state, all_agreed=True).state.result, id="by a shortening"),
    ],
)
def test_after_a_refusal_the_game_is_won_only_at_the_demanded_level_whatever_ends_it(
    ends, demand: Announcement, won: bool
) -> None:
    state = demanding(scenario(**KARO_18, taken=SCHNEIDER_MISSED), demand)
    result = ends(state)
    assert result is not None
    assert settle(result, state.declared.bid).won is won


def test_a_game_played_to_the_tenth_trick_is_lost_when_the_demanded_level_is_missed() -> None:
    state = demanding(scenario(**KARO_18, taken=TENTH_TRICK_TAKEN), SCHNEIDER)
    assert len(state.tricks) == 10
    played = PlayedOut(state.declared, state.tricks, demanded=state.demanded)
    assert not settle(played, state.declared.bid).won
    assert settle(replace(played, demanded=NONE), state.declared.bid).won


@pytest.mark.parametrize("demanded", [SCHNEIDER, SCHWARZ])
@pytest.mark.parametrize(
    ("taken", "thrower"),
    [
        pytest.param(((FOREHAND, 24),) * 3, MIDDLEHAND, id="a declarer who took everything"),
        pytest.param(((MIDDLEHAND, 24),) * 3 + ((FOREHAND, 10),), FOREHAND, id="a declarer who lost"),
    ],
)
def test_a_demanded_level_is_valued_as_an_announced_one_less_the_hand_level_outside_a_hand_game(
    demanded: Announcement, taken: tuple[tuple, ...], thrower
) -> None:
    announced = scenario(**KARO_18, hand=True, announcement=demanded, taken=taken)
    refused = demanding(scenario(**KARO_18, taken=taken), demanded)
    from_demand = value_of(throw_down(refused, thrower).state.result)
    from_announcement = value_of(throw_down(announced, thrower).state.result)
    assert from_demand.won is from_announcement.won
    assert from_demand.value == from_announcement.value - KARO.base_value


@pytest.mark.parametrize("claim", [NONE, SCHNEIDER, SCHWARZ])
@pytest.mark.parametrize("demanded", [NONE, SCHNEIDER, SCHWARZ])
def test_a_shortened_game_is_valued_with_the_demand_as_announced_and_the_claim_less_the_hand_level(
    demanded: Announcement, claim: Announcement
) -> None:
    taken = ((FOREHAND, 10),)
    announced = scenario(**KARO_18, hand=True, announcement=demanded, taken=taken)
    refused = demanding(scenario(**KARO_18, taken=taken), demanded)
    shortened = shorten(refused, all_agreed=True, claim=claim).state.result
    assert shortened is not None
    assert shortened.ending is Ending.SHORTENED
    from_announcement = value_of(shorten(announced, all_agreed=True, claim=claim).state.result)
    assert value_of(shortened).won
    assert value_of(shortened).value == from_announcement.value - KARO.base_value


@pytest.mark.parametrize("demanded", [SCHNEIDER, SCHWARZ])
def test_a_demanded_level_in_a_hand_game_is_valued_exactly_as_the_announced_one(demanded: Announcement) -> None:
    taken = ((MIDDLEHAND, 24),) * 3 + ((FOREHAND, 10),)
    announced = scenario(**KARO_18, hand=True, announcement=demanded, taken=taken)
    refused = demanding(scenario(**KARO_18, hand=True, taken=taken), demanded)
    assert value_of(throw_down(refused, FOREHAND).state.result) == value_of(
        throw_down(announced, FOREHAND).state.result
    )


@pytest.mark.parametrize(
    ("demanded", "expected"),
    [
        pytest.param(SCHNEIDER, Settlement(won=True, value=36, score=36), id="Schneider demanded"),
        pytest.param(SCHWARZ, Settlement(won=True, value=54, score=54), id="Schwarz demanded"),
    ],
)
def test_a_give_up_accepted_after_a_refusal_wins_at_the_demanded_level_as_announced(
    demanded: Announcement, expected: Settlement
) -> None:
    refused = demanding(scenario(**KARO_18), demanded)
    assert accepted(opponent_gives_up(refused).state) == expected


@pytest.mark.parametrize(
    ("demand", "ending"),
    [
        pytest.param(NONE, None, id="without a demand play goes on"),
        pytest.param(SCHNEIDER, None, id="a demanded Schneider does not end it"),
        pytest.param(SCHWARZ, Ending.DECIDED, id="a demanded Schwarz ends it as an announced one does"),
    ],
)
def test_a_demanded_schwarz_ends_the_game_at_the_opponents_first_trick(
    demand: Announcement, ending: Ending | None
) -> None:
    state = demanding(replace(started(KARO, jacks=()), leader=MIDDLEHAND), demand)
    for _ in range(3):
        state = first_accepted(state)
    assert (state.result.ending if state.result else None) is ending


@pytest.mark.parametrize(
    ("demand", "ending"),
    [
        pytest.param(NONE, Ending.CONCEDED, id="without a demand the open play is wrong"),
        pytest.param(SCHWARZ, Ending.REST_TO_OPPONENTS, id="with Schwarz demanded the opponents' first trick ends it"),
    ],
)
def test_the_open_play_search_reads_the_demanded_level(demand: Announcement, ending: Ending) -> None:
    ace, seven, eight = (Card(Suit.PIK, rank) for rank in (Rank.ACE, Rank.SEVEN, Rank.EIGHT))
    heart_ace, heart_seven, heart_eight = (Card(Suit.HERZ, rank) for rank in (Rank.ACE, Rank.SEVEN, Rank.EIGHT))
    state = scenario(**GRAND_MIT_2, taken=((FOREHAND, 10),) * 4 + ((MIDDLEHAND, 10),) * 4)
    state = holding(state, (seven, heart_ace), (ace, heart_seven), (eight, heart_eight), leader=MIDDLEHAND)
    outcome = opponent_plays_open(demanding(state, demand), MIDDLEHAND)
    assert outcome.state.result is not None
    assert outcome.state.result.ending is ending
