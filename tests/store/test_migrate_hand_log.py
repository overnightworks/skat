"""Migration 0060 only adds the hand log's two tables, empty: a table that was written before keeps its steps where
they were.
"""

import pytest
from sqlalchemy import func, select, text

from skat.store.hand_log import hand_steps, hands
from skat.store.migrate import declares_contraction
from tests.support.migrations import revisions_from, run_in_transaction, upgrade_to

pytestmark = pytest.mark.integration


@pytest.fixture
def migrated(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0059")
    for statement in (
        "INSERT INTO tables (id, version, dealer, last_played_at) VALUES ('bid', 8, 2, now())",
        "INSERT INTO series (table_id, number, length, deals) VALUES ('bid', 1, 12, 1)",
        "INSERT INTO auction_actions (table_id, ordinal, position, action, value)"
        " VALUES ('bid', 1, 'middlehand', 'bid', 18)",
    ):
        run_in_transaction(unmigrated_engine, text(statement))
    upgrade_to(unmigrated_engine, "0060")
    return unmigrated_engine


def test_0060_declares_no_contraction():
    assert not declares_contraction(revisions_from("0060")[0])


def test_the_hand_log_starts_empty(migrated):
    with migrated.connect() as connection:
        counts = [
            connection.execute(select(func.count()).select_from(each)).scalar_one() for each in (hand_steps, hands)
        ]

    assert counts == [0, 0]
