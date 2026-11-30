"""An agent's word to continue after each result is stored on its chair: it survives a restart and a hand, and goes
with the occupant, also when a release that does not know the column changes the chair's hands.
"""

import random

import pytest
from sqlalchemy import select, text

from skat.store.schema import chairs
from skat.store.tables import PostgresTableTransactions
from skat.table.ready import ContinuesCommand
from skat.table.records import Actor, OccupantKind, SitDown, StandUp
from skat.table.rules import dealt_next, drawn_hand
from tests.support.seated_tables import NOBODY_CONNECTED, SEATED, save, seated_table

pytestmark = pytest.mark.postgres

MEMBER = Actor(account_id="account-ben", display_name="Ben", kind=OccupantKind.AGENT)
MEMBERS_SEAT = 2
NEWCOMER_SEAT = 3


@pytest.fixture
def table_id(service):
    table_id = seated_table(service, "continue-word", seats=1)
    service.sit(MEMBER, SitDown("sit-continue-word-2", table_id.value, MEMBERS_SEAT), NOBODY_CONNECTED)
    service.sit(SEATED[2], SitDown("sit-continue-word-3", table_id.value, NEWCOMER_SEAT), NOBODY_CONNECTED)
    return table_id


def say_continue(service, table_id, actor=MEMBER):
    return service.continue_after_results(
        actor, ContinuesCommand(f"continue-{actor.account_id}", table_id.value), NOBODY_CONNECTED
    )


def seats_that_continue(stored, transactions, table_id):
    return [chair.seat for chair in stored(transactions, table_id.value).chairs if chair.continues]


def stored_accounts(engine, table_id):
    with engine.connect() as connection:
        return {
            row.seat: row.continue_account
            for row in connection.execute(select(chairs).where(chairs.c.table_id == table_id.value))
        }


def test_the_word_is_stored_for_its_seat_and_survives_a_restart(service, engine, stored, table_id):
    say_continue(service, table_id)

    restarted = PostgresTableTransactions(engine)

    assert seats_that_continue(stored, restarted, table_id) == [MEMBERS_SEAT]


def test_the_word_survives_the_next_hand(service, transactions, stored, table_id):
    say_continue(service, table_id)
    table = stored(transactions, table_id.value)

    save(transactions, dealt_next(table, drawn_hand(table, random.Random(2))))

    assert seats_that_continue(stored, transactions, table_id) == [MEMBERS_SEAT]


def test_the_word_goes_when_its_chair_is_freed_and_the_next_sitter_has_none(
    service, engine, transactions, stored, table_id
):
    say_continue(service, table_id)

    service.stand(MEMBER, StandUp("stand-member", table_id.value), NOBODY_CONNECTED)

    assert stored_accounts(engine, table_id)[MEMBERS_SEAT] is None
    service.sit(MEMBER, SitDown("sit-member-again", table_id.value, MEMBERS_SEAT), NOBODY_CONNECTED)
    assert seats_that_continue(stored, transactions, table_id) == []


def test_a_word_of_an_account_that_no_longer_sits_there_is_not_read(service, engine, transactions, stored, table_id):
    say_continue(service, table_id)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE chairs SET account_id = 'account-dora', display_name = 'Dora' WHERE seat = :seat"),
            {"seat": MEMBERS_SEAT},
        )

    assert seats_that_continue(stored, transactions, table_id) == []
