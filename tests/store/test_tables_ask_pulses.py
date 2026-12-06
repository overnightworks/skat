"""The pulse that asks an awaited agent again is a claim stored beside the table, judged on the service's clock: its
step, under the table's row lock, tells the agents once per due ask and moves the claim to the next ask.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from skat.store.schema import tables
from skat.table.asking import ASK_AGAIN_AFTER
from skat.table.awaiting import awaits_you
from skat.table.records import StandUp
from skat.table.rules import STAND_UP
from tests.support.attendance import streaming
from tests.support.ended_tables import end_as_an_opener_closed_it
from tests.support.seated_tables import MOZART, OPENER, SEATED, seated_table
from tests.support.table_rows import table_value

pytestmark = pytest.mark.postgres

OPENED_AT = datetime(2026, 12, 1, 9, tzinfo=UTC)
FIRST_ASK = OPENED_AT + timedelta(seconds=ASK_AGAIN_AFTER)
SECOND_ASK = OPENED_AT + timedelta(seconds=2 * ASK_AGAIN_AFTER)
EVERYONE = streaming(actor.account_id for actor in (*SEATED, MOZART))
MOZART_ONLY = frozenset({MOZART.account_id})


@pytest.fixture
def clock():
    """The times the service stamps, newest last; a test appends the next time it wants stamped."""
    return [OPENED_AT]


@pytest.fixture
def awaited_table(timed_service):
    """A dealt table where the table waits for Mozart, an agent: it is the seat of Mozart's that is awaited."""
    table_id = seated_table(timed_service, "awaited", people=(SEATED[1], MOZART))
    assert awaits_you(timed_service.view(MOZART, table_id.value, EVERYONE))
    return table_id


@pytest.fixture
def unawaited_table(timed_service):
    """A table with no hand dealt, where Mozart sits and nothing is waited for."""
    return seated_table(timed_service, "unawaited", seats=2, people=(MOZART,))


def claim_of(engine, table_id):
    return table_value(engine, tables.c.ask_due_at, table_id.value)


class TestAPulseThatIsDue:
    def test_tells_the_awaited_agent_and_moves_the_claim_to_the_second_ask(
        self, clock, timed_service, engine, awaited_table
    ):
        clock.append(FIRST_ASK)

        told = timed_service.server_steps().pulse_due_ask(awaited_table)

        assert (told, claim_of(engine, awaited_table)) == (MOZART_ONLY, SECOND_ASK)

    def test_tells_nobody_again_at_the_same_time(self, clock, timed_service, engine, awaited_table):
        clock.append(FIRST_ASK)
        timed_service.server_steps().pulse_due_ask(awaited_table)

        told = timed_service.server_steps().pulse_due_ask(awaited_table)

        assert (told, claim_of(engine, awaited_table)) == (frozenset(), SECOND_ASK)

    def test_at_the_second_ask_tells_the_agent_and_leaves_no_claim_for_the_cap(
        self, clock, timed_service, engine, awaited_table
    ):
        clock.append(FIRST_ASK)
        timed_service.server_steps().pulse_due_ask(awaited_table)
        clock.append(SECOND_ASK)

        told = timed_service.server_steps().pulse_due_ask(awaited_table)

        assert (told, claim_of(engine, awaited_table)) == (MOZART_ONLY, None)

    def test_that_is_stale_after_the_release_before_moved_the_version_tells_nobody_and_waits_a_minute_from_the_wait(
        self, clock, timed_service, engine, awaited_table
    ):
        moved_at = OPENED_AT + timedelta(seconds=100)
        with engine.begin() as connection:
            connection.execute(update(tables).where(tables.c.id == awaited_table.value).values(waiting_since=moved_at))
        clock.append(moved_at + timedelta(seconds=30))

        told = timed_service.server_steps().pulse_due_ask(awaited_table)

        assert (told, claim_of(engine, awaited_table)) == (
            frozenset(),
            moved_at + timedelta(seconds=ASK_AGAIN_AFTER),
        )

    def test_for_an_agent_the_table_does_not_wait_for_tells_nobody_and_moves_the_claim_on(
        self, clock, timed_service, engine, unawaited_table
    ):
        clock.append(FIRST_ASK)

        told = timed_service.server_steps().pulse_due_ask(unawaited_table)

        assert (told, claim_of(engine, unawaited_table)) == (frozenset(), SECOND_ASK)

    def test_on_an_ended_table_tells_nobody_and_clears_the_claim(
        self, clock, timed_service, transactions, engine, unawaited_table
    ):
        end_as_an_opener_closed_it(transactions, unawaited_table.value, FIRST_ASK)
        clock.append(FIRST_ASK)

        told = timed_service.server_steps().pulse_due_ask(unawaited_table)

        assert (told, claim_of(engine, unawaited_table)) == (frozenset(), None)


class TestAVersionMove:
    def test_at_a_table_no_agent_sits_at_leaves_no_claim(self, clock, timed_service, engine):
        table_id = seated_table(timed_service, "persons")
        clock.append(OPENED_AT + timedelta(seconds=17))

        timed_service.run(STAND_UP, OPENER, StandUp("stand-opener", table_id.value), EVERYONE)

        assert claim_of(engine, table_id) is None


def test_the_due_asks_are_the_tables_whose_claim_is_due_on_the_service_clock_earliest_first(clock, timed_service):
    clock.append(OPENED_AT + timedelta(seconds=10))
    claimed_later = seated_table(timed_service, "claimed-later", seats=2, people=(MOZART,))
    clock.append(OPENED_AT)
    claimed_earlier = seated_table(timed_service, "claimed-earlier", seats=2, people=(MOZART,))
    assert timed_service.server_steps().due_asks() == ()
    clock.append(FIRST_ASK + timedelta(seconds=11))

    assert timed_service.server_steps().due_asks() == (claimed_earlier, claimed_later)
