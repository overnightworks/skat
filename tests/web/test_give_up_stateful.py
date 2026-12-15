"""Sequences of give-up requests, answers and cards that the ruled sentences hold for at every step: a refused act
changes nothing, an accepted one is one version, a card takes a standing request back, and answers are
never refused by their own asker."""

from hypothesis import HealthCheck, settings
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule, run_state_machine_as_test
from hypothesis.strategies import sampled_from

from skat.engine.deal import Position
from skat.web.playing import TABLE_GIVE_UP_AGREE_SUFFIX, TABLE_GIVE_UP_DECLINE_SUFFIX, TABLE_GIVE_UP_SUFFIX
from tests.web.support.giving_up import playing_as
from tests.web.support.playing import Table
from tests.web.support.skat import Skat
from tests.web.test_playing_give_up_consent import HERZ_GAME

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND
AFTER_TWO_TRICKS = HERZ_GAME[:6]
ANYONE = [FOREHAND, MIDDLEHAND, REARHAND]
OPPONENTS = [FOREHAND, REARHAND]


def machine_over(sign_in_settings):
    class GiveUpTable(RuleBasedStateMachine):
        def __init__(self):
            super().__init__()
            self.table = Table(Skat(sign_in_settings))
            self.table.declared_hand_game()
            self.table.played_out(AFTER_TWO_TRICKS)

        def playing(self):
            return self.table.record.hand is not None

        def acts(self, suffix, position):
            before = self.table.record
            answer = self.table.act(suffix, self.table.at[position])
            if answer.status_code == 200:
                assert self.table.record.version == before.version + 1 or self.table.record.hand is None
            else:
                assert self.table.record == before

        @rule(position=sampled_from(ANYONE))
        def gives_up(self, position):
            self.acts(TABLE_GIVE_UP_SUFFIX, position)

        @rule(position=sampled_from(OPPONENTS))
        def declines(self, position):
            self.acts(TABLE_GIVE_UP_DECLINE_SUFFIX, position)

        @rule(position=sampled_from(OPPONENTS))
        def agrees(self, position):
            self.acts(TABLE_GIVE_UP_AGREE_SUFFIX, position)

        @precondition(lambda self: self.playing() and len(self.table.record.progress.plays) < len(HERZ_GAME))
        @rule()
        def plays_a_card(self):
            self.table.accepted(HERZ_GAME[len(self.table.record.progress.plays)])
            if self.playing():
                assert playing_as(self.table, self.table.watcher)["give_up"] is None

        @precondition(lambda self: self.playing())
        @invariant()
        def a_request_names_its_asker_and_never_a_no_from_him(self):
            view = playing_as(self.table, self.table.watcher)
            request = view["give_up"]
            assert request is None or request["declined_seat"] != request["asking_seat"]

    return GiveUpTable


def test_give_up_sequences_keep_the_ruled_sentences(sign_in_settings):
    run_state_machine_as_test(
        machine_over(sign_in_settings),
        settings=settings(
            derandomize=True,
            database=None,
            deadline=None,
            max_examples=10,
            stateful_step_count=8,
            suppress_health_check=list(HealthCheck),
        ),
    )
