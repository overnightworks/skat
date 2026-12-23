"""A hand's store: every scene a save writes reads back, and each next step extends, empties or restarts its log."""

from dataclasses import replace

import pytest
from sqlalchemy import text

from skat.store.schema import StepLogRewrittenError
from skat.table.records import EndedTable, HandProgress, TableId
from tests.support.hand_log_scenes import (
    assert_hand_read_back,
    held,
    log_row_counts,
    scene_on,
    scenes,
    stepped,
    stored_base_of,
)
from tests.support.stored_game import ended_at, save

pytestmark = pytest.mark.integration

SCENES = {scene.name: scene for scene in scenes()}
DEALT_SCENES = {name: scene for name, scene in SCENES.items() if scene.dealt}
STEPS = {
    f"{scene.name}, then {step.name}": (scene, step) for scene in DEALT_SCENES.values() for step in scene.next_steps
}


@pytest.fixture(params=SCENES.values(), ids=SCENES.keys())
def scene(request):
    return request.param


@pytest.fixture(params=DEALT_SCENES.values(), ids=DEALT_SCENES.keys())
def dealt_scene(request):
    return request.param


def test_a_save_reads_back_the_hand_with_its_traces(service, transactions, stored, scene):
    table = scene_on(scene, stored_base_of(service, transactions, stored, scene))

    save(transactions, table)

    assert held(stored(transactions, table.id.value)) == held(table)


@pytest.mark.parametrize(("scene", "step"), STEPS.values(), ids=STEPS.keys())
def test_the_next_save_reads_back_the_hand(service, transactions, stored, scene, step):
    before = scene_on(scene, stored_base_of(service, transactions, stored, scene))
    save(transactions, before)
    after = stepped(before, step)

    save(transactions, after)

    assert_hand_read_back(transactions, stored, after)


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

    assert (log_row_counts(engine, table.id.value), type(stored(transactions, table.id.value))) == ([0, 0], EndedTable)


def standing_offer_of(engine, table_id):
    """The stored hand's offer and demanded level."""
    with engine.connect() as connection:
        return tuple(
            connection.execute(
                text("SELECT give_up_offer, give_up_demanded FROM hands WHERE table_id = :id"), {"id": table_id}
            ).one()
        )


def after(scene_name, step_name, table):
    (step,) = (each for each in SCENES[scene_name].next_steps if each.name == step_name)
    return stepped(table, step)


def test_an_offer_and_a_refusal_are_stored_as_the_hand_s_standing_state(service, transactions, stored, engine):
    offer_scene = SCENES["an opponent's give-up offered to the declarer"]
    offer = scene_on(offer_scene, stored_base_of(service, transactions, stored, offer_scene))
    save(transactions, offer)
    stored_offer = standing_offer_of(engine, offer.id.value)

    refusal = after(offer_scene.name, "a refusal", offer)
    save(transactions, refusal)

    assert (stored_offer, standing_offer_of(engine, offer.id.value)) == ((True, "none"), (False, "schneider"))


def test_a_hand_that_ends_after_a_refusal_and_the_next_deal_leave_no_demand_and_no_offer(
    service, transactions, stored, engine
):
    scene = SCENES["a refused offer"]
    refused = scene_on(scene, stored_base_of(service, transactions, stored, scene))
    save(transactions, refused)
    stored_demand = standing_offer_of(engine, refused.id.value)
    ended = after(scene.name, "the end of the game", refused)
    save(transactions, ended)
    after_the_end = standing_offer_of(engine, refused.id.value)
    dealt = after("played out, between hands", "the next deal", ended)
    save(transactions, dealt)

    assert (stored_demand, after_the_end, standing_offer_of(engine, refused.id.value)) == (
        (False, "schneider"),
        (False, "none"),
        (False, "none"),
    )
