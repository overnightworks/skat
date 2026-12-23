import pytest
from sqlalchemy import text

from skat.store.tables import PostgresTableTransactions
from skat.table.records import TableId
from tests.support.migrations import upgrade_to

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
    """A database at 0036 holding a table whose seat 2 is open."""
    upgrade_to(unmigrated_engine, "0036")
    with unmigrated_engine.begin() as connection:
        for statement in RUNNING_HAND:
            connection.execute(text(statement), {"table": TABLE})
    return unmigrated_engine


def test_a_table_stored_before_the_upgrade_reads_with_no_proposal_and_no_aborted_hand(before_the_upgrade):
    upgrade_to(before_the_upgrade, "head")

    with PostgresTableTransactions(before_the_upgrade).begin() as transaction:
        record = transaction.table(TableId(TABLE))

    assert (record.progress.abort_yes, record.progress.aborted) == (frozenset(), False)
