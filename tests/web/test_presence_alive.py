"""A pod is alive while the agents' leases still lapse and the resource changes still arrive."""

import asyncio

import pytest

from tests.support.idle_presence import DeadChanges, idle_changes
from tests.support.in_memory_lease_record import InMemoryAgentPlace, InMemoryLeaseRecord
from tests.web.support.presence import run


class LapseServiceEnds(InMemoryLeaseRecord):
    async def serve_lapses(self, handle):
        raise RuntimeError("the lapse service ends")


@pytest.fixture
def agent_record(time):
    """The agents' leases, whose lapse service ends unexpectedly once a pod serves them."""
    return LapseServiceEnds(time.clock, time.store_timer)


def test_a_fresh_pod_is_alive(holding_with):
    assert holding_with().alive()


def test_a_pod_whose_resource_changes_are_dead_is_not_alive(holding_with):
    assert not holding_with(changes=DeadChanges(InMemoryAgentPlace())).alive()


def test_a_pod_whose_lapse_service_ended_unexpectedly_is_not_alive(holding_with):
    presence = holding_with(changes=idle_changes())

    async def serve_a_moment():
        async with presence.serving_agent_leases():
            await asyncio.sleep(0)

    run(serve_a_moment())

    assert not presence.alive()
