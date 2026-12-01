import pytest
from sqlalchemy import text

from skat.store.migrate import declares_contraction
from tests.support.migrations import downgrade_to, revisions_from, upgrade_to

pytestmark = pytest.mark.postgres

TRIGGERS = text(
    "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"
    " AND tgname IN ('a_deal_clears_the_auction_plans', 'a_change_of_occupant_clears_the_auction_plan')"
    " ORDER BY tgname"
)
FUNCTIONS = text(
    "SELECT proname FROM pg_proc"
    " WHERE proname IN ('a_deal_clears_the_auction_plans', 'a_change_of_occupant_clears_the_auction_plan')"
    " ORDER BY proname"
)
DEFINITIONS = text(
    "SELECT pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal"
    " AND tgname IN ('a_deal_clears_the_auction_plans', 'a_change_of_occupant_clears_the_auction_plan')"
    " UNION ALL SELECT pg_get_functiondef(oid) FROM pg_proc"
    " WHERE proname IN ('a_deal_clears_the_auction_plans', 'a_change_of_occupant_clears_the_auction_plan')"
    " ORDER BY 1"
)
BOTH = ["a_change_of_occupant_clears_the_auction_plan", "a_deal_clears_the_auction_plans"]


def rows_of(engine, query):
    with engine.connect() as connection:
        return connection.execute(query).scalars().all()


def test_the_triggers_that_cleared_the_plans_and_their_functions_are_gone(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0066")

    assert (rows_of(unmigrated_engine, TRIGGERS), rows_of(unmigrated_engine, FUNCTIONS)) == ([], [])


def test_stepping_back_over_the_drop_restores_both_triggers_and_their_functions(unmigrated_engine):
    upgrade_to(unmigrated_engine, "0065")
    definitions_before_the_drop = rows_of(unmigrated_engine, DEFINITIONS)
    upgrade_to(unmigrated_engine, "0066")

    downgrade_to(unmigrated_engine, "0065")

    assert (rows_of(unmigrated_engine, TRIGGERS), rows_of(unmigrated_engine, FUNCTIONS)) == (BOTH, BOTH)
    assert rows_of(unmigrated_engine, DEFINITIONS) == definitions_before_the_drop


def test_0066_declares_a_contraction():
    assert declares_contraction(revisions_from("0066")[0])
