"""A hand's store: every scene a save writes reads back with the log stamped for the release before, whether the step
tables and hand columns of the release before are still in the database or a later release has dropped them.
"""

from dataclasses import replace

import pytest
from sqlalchemy import func, select

from skat.store.hand_log import hand_steps, hands
from skat.store.schema import StepLogRewrittenError
from skat.table.records import EndedTable, HandProgress, TableId
from tests.support.hand_log_scenes import held, scene_on, scenes, stepped, stored_base_of
from tests.support.seated_tables import ended_at, save
from tests.support.step_tables import dropped

pytestmark = pytest.mark.postgres

SCENES = {scene.name: scene for scene in scenes()}
DEALT_SCENES = {name: scene for name, scene in SCENES.items() if scene.dealt}
STEPS = {
    f"{scene.name}, then {step.name}": (scene, step) for scene in DEALT_SCENES.values() for step in scene.next_steps
}


@pytest.fixture(params=[False, True], ids=["old store held", "old store dropped"])
def engine(engine, request):
    if request.param:
        dropped(engine)
    return engine


@pytest.fixture(params=SCENES.values(), ids=SCENES.keys())
def scene(request):
    return request.param


@pytest.fixture(params=DEALT_SCENES.values(), ids=DEALT_SCENES.keys())
def dealt_scene(request):
    return request.param


def stamp_of(engine, table_id):
    with engine.connect() as connection:
        return connection.execute(
            select(hands.c.stamp_version).where(hands.c.table_id == table_id)
        ).scalar_one_or_none()


def test_a_save_reads_back_the_hand_with_its_traces(service, transactions, stored, scene):
    table = scene_on(scene, stored_base_of(service, transactions, stored, scene))

    save(transactions, table)

    assert held(stored(transactions, table.id.value)) == held(table)


def test_a_save_stamps_the_log_with_the_version_of_a_table_that_dealt(service, transactions, stored, engine, scene):
    table = scene_on(scene, stored_base_of(service, transactions, stored, scene))

    save(transactions, table)

    assert stamp_of(engine, table.id.value) == (table.version if scene.dealt else None)


@pytest.mark.parametrize(("scene", "step"), STEPS.values(), ids=STEPS.keys())
def test_the_next_save_reads_back_the_hand_and_stamps_the_log_with_the_version(
    service, transactions, stored, engine, scene, step
):
    before = scene_on(scene, stored_base_of(service, transactions, stored, scene))
    save(transactions, before)
    after = stepped(before, step)

    save(transactions, after)

    assert (held(stored(transactions, after.id.value)), stamp_of(engine, after.id.value)) == (
        held(after),
        after.version,
    )


def test_a_save_that_empties_a_passed_in_hands_log_raises_and_the_log_keeps_the_hand(service, transactions, stored):
    passed_in_scene = SCENES["passed in, between hands"]
    passed_in = scene_on(passed_in_scene, stored_base_of(service, transactions, stored, passed_in_scene))
    save(transactions, passed_in)
    emptied = replace(passed_in, version=passed_in.version + 1, progress=HandProgress())

    with pytest.raises(StepLogRewrittenError):
        save(transactions, emptied)

    assert held(stored(transactions, passed_in.id.value)) == held(passed_in)


def test_the_end_of_a_table_forgets_its_hand_log(service, transactions, stored, engine, dealt_scene):
    table = scene_on(dealt_scene, stored_base_of(service, transactions, stored, dealt_scene))
    save(transactions, table)

    ended_at(transactions, TableId(table.id.value))

    with engine.connect() as connection:
        counts = [
            connection.execute(
                select(func.count()).select_from(each).where(each.c.table_id == table.id.value)
            ).scalar_one()
            for each in (hand_steps, hands)
        ]
    assert (counts, type(stored(transactions, table.id.value))) == ([0, 0], EndedTable)
