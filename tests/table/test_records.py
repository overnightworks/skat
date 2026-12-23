"""A command kind decides with the clock read at the decision and names the receipt's payload of a request."""

from datetime import UTC, datetime

import pytest

from skat.table.records import (
    BAGUETTE_PENALTY_MAX,
    BAGUETTE_PENALTY_MIN,
    Actor,
    BaguetteOptions,
    Decision,
    StandUp,
    TableRecord,
    clocked_command_kind,
    command_kind,
    table_payload,
)
from tests.support.seated_tables import a_table

ACTOR = Actor("account-anna", "Anna")
REQUEST = StandUp(command_id="command-1", table_id="0" * 32)
NOON = datetime(2026, 12, 1, 12, tzinfo=UTC)


def test_the_table_alone_is_the_payload_of_a_request_without_a_number():
    assert table_payload(REQUEST) == "0" * 32


def test_a_kind_without_a_clock_decides_without_reading_one():
    kind = command_kind("name", table_payload, lambda table, _actor, _command: Decision(table))
    table = a_table()

    def clock_that_must_not_be_read() -> datetime:
        raise AssertionError

    assert kind.decide(table, ACTOR, REQUEST, clock_that_must_not_be_read) == Decision(table)


def test_a_clocked_kind_reads_the_clock_only_when_it_decides():
    readings: list[datetime] = []

    def clock() -> datetime:
        readings.append(NOON)
        return NOON

    def decide(table: TableRecord, _actor: Actor, _command: StandUp, now: datetime) -> Decision:
        return Decision(table, holder=now.isoformat())

    kind = clocked_command_kind("name", table_payload, decide)
    assert readings == []

    assert kind.decide(a_table(), ACTOR, REQUEST, clock).holder == NOON.isoformat()
    assert len(readings) == 1


@pytest.mark.parametrize("penalty", [BAGUETTE_PENALTY_MIN, BAGUETTE_PENALTY_MAX], ids=["lowest", "highest"])
def test_a_baguette_penalty_within_its_bounds_is_kept(penalty):
    assert BaguetteOptions(penalty).penalty == penalty


@pytest.mark.parametrize("penalty", [BAGUETTE_PENALTY_MIN - 1, BAGUETTE_PENALTY_MAX + 1], ids=["zero", "above"])
def test_a_baguette_penalty_outside_its_bounds_is_refused(penalty):
    with pytest.raises(ValueError, match="penalty"):
        BaguetteOptions(penalty)
