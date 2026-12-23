import pytest
from sqlalchemy import text

from tests.support.migrations import upgrade_to
from tests.support.postgres import stored_table

pytestmark = pytest.mark.integration

TABLE = "0123456789abcdef0123456789abcdef"
RUNNING_HAND = (
    "INSERT INTO tables (id, version, dealer, last_played_at) VALUES (:table, 9, 2, now())",
    "INSERT INTO chairs (table_id, seat, account_id, display_name, occupant_kind) VALUES"
    " (:table, 1, 'account-anna', 'Anna', 'person'), (:table, 2, NULL, NULL, NULL),"
    " (:table, 3, 'account-mozart', 'Mozart', 'agent')",
)


@pytest.fixture
def before_the_upgrade(unmigrated_engine):
    """A database at 0035 holding a table whose seat 2 was freed before the upgrade."""
    upgrade_to(unmigrated_engine, "0035")
    with unmigrated_engine.begin() as connection:
        for statement in RUNNING_HAND:
            connection.execute(text(statement), {"table": TABLE})
    return unmigrated_engine


def test_a_chair_freed_before_the_upgrade_reads_with_no_former_holder(before_the_upgrade):
    upgrade_to(before_the_upgrade, "head")

    record = stored_table(before_the_upgrade, TABLE)

    assert record.progress.former_holders == frozenset()
    assert [chair.occupant is None for chair in record.chairs] == [False, True, False]
