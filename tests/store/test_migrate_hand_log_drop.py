"""Migration 0067 drops the hand's old store as a contraction: a hand the hand log holds reads the same after it, the
database serves the revisions a contraction allows, and the hand log of the release that ships it leaves the stamp
empty.
"""

import pytest

from skat.store.hand_log import hands
from skat.store.migrate import declares_contraction
from tests.support.hand_log_scenes import held, log_row_counts, scene_on, scenes, stored_base_of
from tests.support.migrations import revisions_from, served_revisions, upgrade_to
from tests.support.step_tables import (
    allow_saves_of_the_give_up_refusal,
    allow_saves_without_a_stamp,
    migrate_after_saves,
)
from tests.support.stored_game import save
from tests.support.table_rows import stored_value

pytestmark = pytest.mark.postgres

DEALT_SCENES = {scene.name: scene for scene in scenes() if scene.dealt}
RUNNING_HANDS = {
    name: DEALT_SCENES[name]
    for name in (
        "mid-auction",
        "the Ramsch stage after a put",
        "cards with words, a word after the last card",
        "a half-agreed shortening",
        "open play",
        "abort votes",
    )
}


class TestARunningHandAt0066:
    @pytest.fixture
    def engine(self, unmigrated_engine):
        upgrade_to(unmigrated_engine, "0066")
        allow_saves_without_a_stamp(unmigrated_engine)
        allow_saves_of_the_give_up_refusal(unmigrated_engine)
        return unmigrated_engine

    @pytest.mark.parametrize("scene", RUNNING_HANDS.values(), ids=RUNNING_HANDS.keys())
    def test_reads_the_same_view_and_act_traces_after_the_migrate(self, service, transactions, stored, engine, scene):
        table = scene_on(scene, stored_base_of(service, transactions, stored, scene))
        save(transactions, table)
        before = held(stored(transactions, table.id.value))

        migrate_after_saves(engine)

        assert held(stored(transactions, table.id.value)) == before

    def test_the_run_serves_both_revisions(self, engine):
        upgrade_to(engine, "0067")

        assert served_revisions(engine) == {"0066", "0067"}


@pytest.mark.parametrize("start", ["0064", "0065"])
def test_a_run_that_begins_before_0066_serves_0067_alone(unmigrated_engine, start):
    upgrade_to(unmigrated_engine, start)

    upgrade_to(unmigrated_engine, "0067")

    assert served_revisions(unmigrated_engine) == {"0067"}


def test_0067_declares_a_contraction():
    assert declares_contraction(revisions_from("0067")[0])


def test_a_hand_saved_by_this_release_leaves_the_stamp_empty(service, transactions, stored, engine):
    scene = DEALT_SCENES["open play"]
    table = scene_on(scene, stored_base_of(service, transactions, stored, scene))

    save(transactions, table)

    assert (log_row_counts(engine, table.id.value)[1], stored_value(engine, hands.c.stamp_version, table.id.value)) == (
        1,
        None,
    )
