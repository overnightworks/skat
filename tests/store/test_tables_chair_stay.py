"""A chair stores the version that seated its occupant, so a stay is told apart from the earlier ones of the account."""

import pytest

from skat.store.migrate import create_store_engine
from skat.table.records import Actor, CreateTable, SitDown, StandUp
from skat.table.rules import STAND_UP
from tests.support.attendance import streaming
from tests.support.postgres import stored_table

pytestmark = pytest.mark.integration

ANNA = Actor(account_id="account-anna", display_name="Anna")
NOBODY_CONNECTED = streaming()


def stay_of(engine, table_id, account_id):
    return next(
        chair.seated_at
        for chair in stored_table(engine, table_id).chairs
        if chair.occupant is not None and chair.occupant.account_id == account_id
    )


def test_a_stay_reads_the_same_in_a_fresh_store_and_a_new_sit_starts_another(service, engine, database_url):
    table_id = service.create(ANNA, CreateTable(command_id="open-stay")).id
    opened = stay_of(engine, table_id, ANNA.account_id)
    service.run(STAND_UP, ANNA, StandUp("stand-stay", table_id), NOBODY_CONNECTED)
    service.sit(ANNA, SitDown("sit-stay", table_id, 1), NOBODY_CONNECTED)
    sat_again = stay_of(engine, table_id, ANNA.account_id)

    restarted = create_store_engine(database_url)
    try:
        after_restart = stay_of(restarted, table_id, ANNA.account_id)
    finally:
        restarted.dispose()

    assert after_restart == sat_again
    assert sat_again != opened
