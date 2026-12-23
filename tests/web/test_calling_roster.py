"""The roster offers one entry per agent that listens under the issuer on its standing and has a lease, carrying the
name and owner its lease keeps and a key derived from the session secret, the same on every pod. A place store or
lease record that does not answer lists no agent until it answers again.
"""

import asyncio

import pytest
from agents.mcp_server import MemberLeases, PlaceStoreError
from agents.member import MemberFacts
from agents.tools import Principal

from skat.web.calling import AgentRoster
from tests.support.in_memory_lease_record import InMemoryLeaseRecord

pytestmark = pytest.mark.integration

ISSUER = "an-issuer"
NOVA = Principal(iss=ISSUER, sub="agent-nova")
BACH = Principal(iss=ISSUER, sub="agent-bach")
SIGNING_KEY = b"a-session-secret-of-the-test"


class Listeners:
    """The place store as the roster reads it: who listens now, or a store that does not answer."""

    def __init__(self, *listening):
        self.listening = frozenset(listening)
        self.fails = False

    async def __call__(self, uri):
        if self.fails:
            raise PlaceStoreError("the store does not answer")
        return self.listening


@pytest.fixture
def listeners():
    return Listeners(NOVA)


async def no_lapse_handled(_principal, _generation):
    pass


@pytest.fixture
def records():
    """The lease record the pods share, as the roster reads it through agents' `MemberLeases`."""
    return InMemoryLeaseRecord()


def roster_of(listeners, records):
    return AgentRoster(listeners, ISSUER, MemberLeases(records, lease_ended=no_lapse_handled), SIGNING_KEY)


def entries_of(roster):
    return asyncio.run(roster.entries())


def heard(records, principal, facts):
    asyncio.run(records.renew(principal, facts))


class TestAnEntryExistsWhileTheAgentListensAndItsRecordStands:
    def test_the_entry_carries_the_name_and_owner_of_the_record(self, listeners, records):
        roster = roster_of(listeners, records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))

        entry = entries_of(roster)[NOVA.sub]

        assert (entry.name, entry.owner) == ("Nova", "owner-felix")

    def test_a_listener_without_a_lease_has_no_entry(self, listeners, records):
        assert entries_of(roster_of(listeners, records)) == {}

    def test_a_lease_without_a_listener_has_no_entry(self, records):
        roster = roster_of(Listeners(), records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))

        assert entries_of(roster) == {}

    def test_a_listener_under_another_issuer_has_no_entry(self, records):
        stranger = Principal(iss="another-issuer", sub=NOVA.sub)
        roster = roster_of(Listeners(stranger), records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))

        assert entries_of(roster) == {}

    def test_a_later_renewal_replaces_the_name_and_owner_and_keeps_the_key(self, listeners, records):
        roster = roster_of(listeners, records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))
        key = entries_of(roster)[NOVA.sub].key

        heard(records, NOVA, MemberFacts(owner="owner-anna", name="Nova2"))

        entry = entries_of(roster)[NOVA.sub]
        assert (entry.owner, entry.name, entry.key) == ("owner-anna", "Nova2", key)

    def test_two_agents_of_one_owner_with_one_name_are_two_entries(self, records):
        roster = roster_of(Listeners(NOVA, BACH), records)
        for principal in (NOVA, BACH):
            heard(records, principal, MemberFacts(owner="owner-felix", name="Mozart"))

        assert set(entries_of(roster)) == {NOVA.sub, BACH.sub}


class TestAStoreThatDoesNotAnswer:
    def test_a_place_store_that_does_not_answer_lists_no_agent_until_it_answers(self, listeners, records):
        roster = roster_of(listeners, records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))
        listeners.fails = True
        while_down = entries_of(roster)
        listeners.fails = False

        assert (while_down, set(entries_of(roster))) == ({}, {NOVA.sub})

    def test_a_lease_record_that_does_not_answer_lists_no_agent_until_it_answers(self, listeners, records):
        roster = roster_of(listeners, records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))
        records.reading_fails = [PlaceStoreError("the store does not answer")]
        while_down = entries_of(roster)

        assert (while_down, set(entries_of(roster))) == ({}, {NOVA.sub})


class TestARowKeyIsTheRostersOwn:
    def test_an_entry_has_the_key_of_its_account(self, listeners, records):
        roster = roster_of(listeners, records)
        heard(records, NOVA, MemberFacts(owner="owner-felix", name="Nova"))

        assert entries_of(roster)[NOVA.sub].key == roster.key_of(NOVA.sub)
