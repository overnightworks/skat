"""Migration 0065 moves every live table that has dealt into the hand log, whatever it was written as by the release
before the hand log, and the database then serves the revisions the migration's contraction allows.
"""

import pytest
from sqlalchemy import func, select, text

from skat.store.hand_log import hand_steps, hands
from skat.store.migrate import declares_contraction, migrate
from skat.table.records import TableId
from tests.support.hand_log_scenes import held, scene_on, scenes, stored_base_of
from tests.support.migrations import head_revision, revisions_from, served_revisions, upgrade_to
from tests.support.seated_tables import ended_at, save, seated_table
from tests.support.step_tables import STEP_TABLES, written_by_the_release_before

pytestmark = pytest.mark.postgres

SCENES = {scene.name: scene for scene in scenes()}
DEALT_SCENES = {name: scene for name, scene in SCENES.items() if scene.dealt}
STAMPS = ("missing", "stale")


@pytest.fixture
def engine(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0064")
    return unmigrated_engine


def row_counts(engine, table_id):
    with engine.connect() as connection:
        return [
            connection.execute(select(func.count()).select_from(each).where(each.c.table_id == table_id)).scalar_one()
            for each in (hand_steps, hands)
        ]


def stamp_of(engine, table_id):
    with engine.connect() as connection:
        return connection.execute(
            select(hands.c.stamp_version).where(hands.c.table_id == table_id)
        ).scalar_one_or_none()


def log_rows_of(engine, table_id):
    with engine.connect() as connection:
        return [
            connection.execute(
                select(each).where(each.c.table_id == table_id).order_by(*each.primary_key.columns)
            ).all()
            for each in (hand_steps, hands)
        ]


def written_before(service, transactions, stored, engine, scene, stamp):
    """The scene's table, written as the release before the hand log leaves it."""
    table = scene_on(scene, stored_base_of(service, transactions, stored, scene))
    save(transactions, table)
    written_by_the_release_before(engine, table, stamp=stamp)
    return table


@pytest.mark.parametrize("stamp", STAMPS)
@pytest.mark.parametrize("scene", DEALT_SCENES.values(), ids=DEALT_SCENES.keys())
def test_a_live_table_that_dealt_reads_the_same_hand_and_traces_after_the_backfill(
    service, transactions, stored, engine, scene, stamp
):
    table = written_before(service, transactions, stored, engine, scene, stamp)

    migrate(engine)

    assert (held(stored(transactions, table.id.value)), stamp_of(engine, table.id.value)) == (
        held(table),
        table.version,
    )


def test_a_live_table_that_never_dealt_gets_no_rows(service, transactions, stored, engine):
    table = written_before(service, transactions, stored, engine, SCENES["a table with no deal"], "missing")

    migrate(engine)

    assert (row_counts(engine, table.id.value), held(stored(transactions, table.id.value))) == ([0, 0], held(table))


def test_every_table_among_several_reads_its_own_hand_after_the_backfill(service, transactions, stored, engine):
    chosen = [SCENES[name] for name in ("mid-auction", "cards with words, a word after the last card", "open play")]
    tables = [
        scene_on(scene, stored(transactions, seated_table(service, f"table-{number}").value))
        for number, scene in enumerate(chosen)
    ]
    for table, stamp in zip(tables, ("missing", "stale", "missing"), strict=True):
        save(transactions, table)
        written_by_the_release_before(engine, table, stamp=stamp)

    migrate(engine)

    assert [held(stored(transactions, table.id.value)) for table in tables] == [held(table) for table in tables]


def test_a_table_the_hand_log_holds_current_keeps_its_rows(service, transactions, stored, engine):
    table = scene_on(SCENES["mid-auction"], stored_base_of(service, transactions, stored, SCENES["mid-auction"]))
    save(transactions, table)
    before = log_rows_of(engine, table.id.value)

    migrate(engine)

    assert (log_rows_of(engine, table.id.value), held(stored(transactions, table.id.value))) == (before, held(table))


def test_an_ended_table_loses_the_rows_the_release_before_left(service, transactions, stored, engine):
    scene = SCENES["mid-auction"]
    table = scene_on(scene, stored_base_of(service, transactions, stored, scene))
    save(transactions, table)
    kept = log_rows_of(engine, table.id.value)
    ended_at(transactions, TableId(table.id.value))
    with engine.begin() as connection:
        for each, rows in zip((hand_steps, hands), kept, strict=True):
            connection.execute(each.insert(), [row._asdict() for row in rows])
    assert row_counts(engine, table.id.value) == [len(kept[0]), 1]

    migrate(engine)

    assert row_counts(engine, table.id.value) == [0, 0]


def test_the_step_tables_are_empty_after_the_backfill(service, transactions, stored, engine):
    written_before(
        service, transactions, stored, engine, SCENES["cards with words, a word after the last card"], "missing"
    )

    migrate(engine)

    with engine.connect() as connection:
        counts = [connection.execute(text(f"SELECT count(*) FROM {name}")).scalar_one() for name in STEP_TABLES]  # noqa: S608 - fixed names
    assert counts == [0] * len(STEP_TABLES)


def test_0065_declares_a_contraction():
    assert declares_contraction(revisions_from("0065")[0])


def test_a_run_from_0059_through_0065_serves_0065_alone(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0059")

    upgrade_to(unmigrated_engine, "0065")

    assert served_revisions(unmigrated_engine) == {"0065"}


def test_a_run_from_0064_through_0065_serves_both(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0064")

    upgrade_to(unmigrated_engine, "0065")

    assert served_revisions(unmigrated_engine) == {"0064", "0065"}


def test_a_database_from_0059_migrated_to_the_head_serves_the_head_alone(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0059")

    migrate(unmigrated_engine)

    assert served_revisions(unmigrated_engine) == {head_revision()}
