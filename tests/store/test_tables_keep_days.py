"""The days an agent's runner keeps what it remembers are stored on its chair: they survive a restart and go with
the occupant, also when a release that does not know the columns changes the chair's hands.
"""

from dataclasses import replace

import pytest

from skat.store.schema import chairs
from skat.store.tables import PostgresTableTransactions
from skat.table.records import Actor, OccupantKind, SitDown, StandUp
from tests.support.seated_tables import NOBODY_CONNECTED, SEATED, seated_table
from tests.support.stored_game import save
from tests.support.table_rows import chair_columns, put_another_account_in_the_chair

pytestmark = pytest.mark.postgres

MEMBER = Actor(account_id="account-ben", display_name="Ben", kind=OccupantKind.AGENT)
MEMBERS_SEAT = 2
NEWCOMER_SEAT = 3
KEPT_DAYS = 30


@pytest.fixture
def table_id(service, transactions, stored):
    table_id = seated_table(service, "keep-days", seats=1)
    service.sit(MEMBER, SitDown("sit-keep-days-2", table_id.value, MEMBERS_SEAT), NOBODY_CONNECTED)
    service.sit(SEATED[2], SitDown("sit-keep-days-3", table_id.value, NEWCOMER_SEAT), NOBODY_CONNECTED)
    table = stored(transactions, table_id.value)
    chair = table.chairs[MEMBERS_SEAT - 1]
    named = replace(chair, occupant=replace(chair.occupant, keep_days=KEPT_DAYS))
    save(
        transactions,
        replace(table, chairs=tuple(named if each.seat == MEMBERS_SEAT else each for each in table.chairs)),
    )
    return table_id


def kept_days(stored, transactions, table_id):
    return [
        None if chair.occupant is None else chair.occupant.keep_days
        for chair in stored(transactions, table_id.value).chairs
    ]


def test_the_period_is_stored_for_its_seat_and_survives_a_restart(engine, stored, table_id):
    restarted = PostgresTableTransactions(engine)

    assert kept_days(stored, restarted, table_id) == [None, KEPT_DAYS, None]


def test_the_period_goes_when_its_chair_is_freed_and_the_next_sitter_has_none(
    service, engine, transactions, stored, table_id
):
    service.stand(MEMBER, StandUp("stand-member", table_id.value), NOBODY_CONNECTED)

    assert chair_columns(engine, table_id.value, chairs.c.keep_account, chairs.c.keep_days)[MEMBERS_SEAT] == (
        None,
        None,
    )
    service.sit(MEMBER, SitDown("sit-member-again", table_id.value, MEMBERS_SEAT), NOBODY_CONNECTED)
    assert kept_days(stored, transactions, table_id) == [None, None, None]


def test_a_period_of_an_account_that_no_longer_sits_there_is_not_read(engine, transactions, stored, table_id):
    put_another_account_in_the_chair(engine, table_id.value, MEMBERS_SEAT)

    assert kept_days(stored, transactions, table_id) == [None, None, None]
