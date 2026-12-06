"""A pod is alive while the agents' leases still lapse and the resource changes still arrive."""

import asyncio

from agents.mcp_server import ResourceChanges

from tests.support.idle_presence import idle_changes
from tests.support.in_memory_lease_record import InMemoryAgentPlace
from tests.web.support.presence import run


class DeadChanges(ResourceChanges):
    """Resource changes whose subscription has failed for good."""

    @property
    def dead(self) -> bool:
        return True


async def lapse_service_ends_unexpectedly(_handle):
    raise RuntimeError("the lapse service ends")


def test_a_fresh_pod_is_alive(holding_with):
    assert holding_with().alive()


def test_a_pod_whose_resource_changes_are_dead_is_not_alive(holding_with):
    assert not holding_with(changes=DeadChanges(InMemoryAgentPlace())).alive()


def test_a_pod_whose_lapse_service_ended_unexpectedly_is_not_alive(holding_with, agent_record, monkeypatch):
    monkeypatch.setattr(agent_record, "serve_lapses", lapse_service_ends_unexpectedly)
    presence = holding_with(changes=idle_changes())

    async def serve_a_moment():
        async with presence.serving_agent_leases():
            await asyncio.sleep(0)

    run(serve_a_moment())

    assert not presence.alive()
