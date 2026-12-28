"""The standing of a member follows its chair: sitting, standing up, the hold's freeing and the end of the table."""

from contextlib import nullcontext

import pytest
from agents.calling import CallOutcome
from agents.member import StandingState

from skat.table.records import CreateTable, EndedTable, Ending, TableId
from tests.support.attendance import streaming
from tests.support.member_place_scene import (
    BACH,
    MOZART,
    OPENER,
    OWNER,
    UNKNOWN_TABLE,
    VISITOR,
    Scene,
    active_standing,
)
from tests.support.played_game import after_the_first_game


@pytest.fixture
def scene():
    return Scene()


def absent_table(scene):
    return TableId(UNKNOWN_TABLE)


def ended_table(scene):
    table_id = TableId(scene.table_id)
    scene.store.tables[scene.table_id] = EndedTable(table_id, 9, Ending.empty(3600))
    return table_id


class TestTheStandingFollowsTheChair:
    def test_an_agent_that_sat_by_the_link_or_opened_a_table_is_active(self, scene):
        scene.sit(MOZART, 2)
        opened = scene.service.create(MOZART, CreateTable(command_id="command-mozart")).id

        assert {standing.place.id: standing.state for standing in scene.standing()} == {
            scene.table_id: StandingState.ACTIVE,
            opened: StandingState.ACTIVE,
        }

    def test_an_agent_that_stood_up_is_absent_and_sits_again(self, scene):
        scene.sit(MOZART, 2)
        scene.stand(MOZART)

        assert scene.standing() == ()
        assert scene.sit(MOZART, 2).refusal is None
        assert scene.standing() == (active_standing(scene),)

    def test_the_holds_freeing_of_the_chair_ends_the_membership(self, scene):
        scene.sit(MOZART, 2)

        scene.store.hold_due(scene.table_id, MOZART.account_id)
        assert (
            scene.service.server_steps().free_held_chair(TableId(scene.table_id), MOZART.account_id, nullcontext(True))
            is True
        )

        assert scene.standing() == ()

    def test_the_holds_freeing_keeps_an_agents_chair_and_its_standing_at_a_dealt_table_between_games(self, scene):
        scene.sit(VISITOR, 2)
        scene.sit(MOZART, 3)
        scene.store.tables[scene.table_id] = after_the_first_game(scene.table)
        scene.signals.clear()
        before = scene.snapshot()

        scene.store.hold_due(scene.table_id, MOZART.account_id)
        freed = scene.service.server_steps().free_held_chair(
            TableId(scene.table_id), MOZART.account_id, nullcontext(True)
        )

        assert freed is False
        assert (scene.snapshot(), scene.standing(), scene.signals) == (before, (active_standing(scene),), [])

    @pytest.mark.parametrize(
        "table_to_tell",
        [absent_table, ended_table],
        ids=["absent-table", "ended-table"],
    )
    def test_a_stream_at_an_absent_or_ended_table_tells_nobody(self, scene, table_to_tell):
        scene.sit(MOZART, 3)
        scene.signals.clear()

        scene.service.server_steps().tell_standing_after_stream(table_to_tell(scene), VISITOR.account_id)

        assert scene.signals == []

    def test_the_holds_freeing_of_an_owner_at_a_dealt_table_ends_its_invitation_and_keeps_its_chair(self, scene):
        scene.sit(VISITOR, 2)
        scene.invite()
        scene.sit(BACH, 3)
        scene.store.tables[scene.table_id] = after_the_first_game(scene.table)
        chairs = scene.table.chairs
        scene.signals.clear()

        scene.store.hold_due(scene.table_id, OWNER)
        freed = scene.service.server_steps().free_held_chair(TableId(scene.table_id), OWNER, nullcontext(True))

        assert freed is False
        assert (scene.table.chairs, scene.book().ended_call.outcome) == (chairs, CallOutcome.OWNER_AWAY)
        assert scene.standing() == ()
        assert scene.signals == [(frozenset({MOZART.account_id}), ())]

    def test_the_end_of_the_table_ends_the_membership_and_removes_its_book_rows(self, scene):
        scene.invite(BACH)
        scene.sit(MOZART, 2)
        scene.stand(OPENER)

        assert (
            scene.service.server_steps().end_empty_table(TableId(scene.table_id), nullcontext(streaming()), 0) is True
        )

        assert (scene.standing(), scene.standing(BACH)) == ((), ())
        assert scene.store.book == {}

    def test_an_invitation_to_an_agent_that_holds_a_chair_shows_only_the_chair(self, scene):
        scene.invite()
        scene.sit(MOZART, 3)

        assert scene.standing() == (active_standing(scene),)
