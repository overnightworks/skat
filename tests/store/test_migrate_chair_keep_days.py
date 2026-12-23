import pytest
from sqlalchemy import text

from skat.store.tables import PostgresTableTransactions
from skat.table.records import TableId
from tests.support.migrations import upgrade_to

pytestmark = pytest.mark.integration

TABLE = "0123456789abcdef0123456789abcdef"


def test_every_stored_chair_reads_without_a_keep_period_after_the_upgrade(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0063")
    with unmigrated_engine.begin() as connection:
        connection.execute(text("INSERT INTO tables (id, version) VALUES (:table, 7)"), {"table": TABLE})
        connection.execute(text("INSERT INTO series (table_id, number) VALUES (:table, 1)"), {"table": TABLE})
        connection.execute(
            text(
                "INSERT INTO chairs (table_id, seat, account_id, display_name, occupant_kind) VALUES"
                " (:table, 1, 'account-anna', 'Anna', 'person'), (:table, 2, 'account-mozart', 'Mozart', 'agent'),"
                " (:table, 3, NULL, NULL, NULL)"
            ),
            {"table": TABLE},
        )

    upgrade_to(unmigrated_engine, "head")

    with PostgresTableTransactions(unmigrated_engine).begin() as transaction:
        chairs = transaction.table(TableId(TABLE)).chairs
    assert [None if chair.occupant is None else chair.occupant.keep_days for chair in chairs] == [None, None, None]
