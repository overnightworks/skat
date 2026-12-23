import pytest
from sqlalchemy import text

from tests.support.migrations import upgrade_to

pytestmark = pytest.mark.integration

TABLE = "0123456789abcdef0123456789abcdef"
TABLE_VERSION = 9
RUNNING_HAND = (
    "INSERT INTO tables (id, version, dealer, last_played_at) VALUES (:table, :version, 2, now())",
    "INSERT INTO chairs (table_id, seat, account_id, display_name, occupant_kind) VALUES"
    " (:table, 1, 'account-anna', 'Anna', 'person'), (:table, 2, NULL, NULL, NULL),"
    " (:table, 3, 'account-mozart', 'Mozart', 'agent')",
)


def test_a_chair_seated_before_the_upgrade_takes_the_tables_version_and_a_free_chair_none(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0061")
    with unmigrated_engine.begin() as connection:
        for statement in RUNNING_HAND:
            connection.execute(text(statement), {"table": TABLE, "version": TABLE_VERSION})

    upgrade_to(unmigrated_engine, "head")

    with unmigrated_engine.connect() as connection:
        stays = connection.execute(
            text("SELECT seated_at FROM chairs WHERE table_id = :table ORDER BY seat"), {"table": TABLE}
        ).scalars()
        assert list(stays) == [TABLE_VERSION, 0, TABLE_VERSION]
