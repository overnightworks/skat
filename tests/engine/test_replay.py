"""A hand read back from its stored steps is the state those steps led to."""

from hypothesis import given

from skat.engine.bidding import auction_after
from skat.engine.declaration import declaring_after
from skat.engine.ramsch import ramsch_after
from skat.engine.schieberamsch import pushing_after
from skat.engine.tricks import playing_after
from tests.support.engine_strategies import auctions, declared_hands, games, pushed_hands, ramsches


@given(auctions())
def test_an_auction_read_back_at_any_length_is_the_auction_step_by_step(course) -> None:
    for length, state in enumerate(course.states):
        assert auction_after(course.steps[:length]) == state


@given(declared_hands())
def test_a_declaring_read_back_at_any_length_is_the_declaring_step_by_step(declared) -> None:
    course = declared.declaring
    for length, state in enumerate(course.states):
        assert declaring_after(course.start, course.steps[:length]) == state


@given(games())
def test_a_game_read_back_at_any_length_is_the_game_card_by_card(course) -> None:
    for length, state in enumerate(course.states):
        assert playing_after(course.start, course.steps[:length]) == state


@given(ramsches())
def test_a_ramsch_read_back_at_any_length_is_the_ramsch_card_by_card(course) -> None:
    for length, state in enumerate(course.states):
        assert ramsch_after(course.start, course.steps[:length]) == state


@given(pushed_hands())
def test_a_pushing_read_back_at_any_length_is_the_pushing_step_by_step(pushed) -> None:
    course = pushed.pushing
    for length, state in enumerate(course.states):
        assert pushing_after(course.start, course.steps[:length], pushed.options) == state
