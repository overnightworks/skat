"""A person not known to have said yes to agents and an agent never share a table: her sit is refused where an agent
sits, an agent's sit and accept are refused where she sits, and a person known yes and an agent sit together.
"""

import json

import pytest

from skat.table.records import Refusal
from tests.support.sign_in_settings import TEST_ISSUER
from tests.web.support.agent import Agent, write_invitation
from tests.web.support.sharing import ServedList
from tests.web.support.skat import running_skat, streams_of

NOT_EVERYONE_AGREED = {"refused": "not_everyone_agreed"}
NO_SHARING_LIST = {"refused": "no_sharing_list"}


@pytest.fixture
def served():
    return ServedList()


@pytest.fixture
def skat(hold, issuer, time, served):
    yield from running_skat(hold, issuer, time, sharing_list=served)


@pytest.fixture
def owner(skat, served):
    """The person who opens the table and the agent works for, who said yes to agents."""
    member = skat.member()
    served.yes.add(member[1].id)
    return member


@pytest.fixture
def agent(skat, issuer, owner):
    return Agent(skat, issuer, agent_owner=owner[1].id)


@pytest.fixture
def table_id(skat, owner):
    return skat.opened_table(owner[0])


def sit(skat, headers, table_id, seat, command_id="command-sit"):
    answer = skat.sit(headers, table_id, seat, command_id=command_id)
    skat.client.cookies.clear()
    return answer


def occupants(skat, table_id):
    return [
        None if chair.occupant is None else chair.occupant.kind.value for chair in skat.store.tables[table_id].chairs
    ]


class TestAPersonRefusedWhereAnAgentSits:
    def test_who_has_not_said_yes_is_refused_with_a_link_to_the_choice_and_may_sit_once_she_has(
        self, skat, served, agent, table_id
    ):
        agent.sit_down(table_id, 2)
        stranger, account = skat.member()

        refused = sit(skat, stranger, table_id, 3)
        served.yes.add(account.id)
        retried = sit(skat, stranger, table_id, 3)

        body = refused.json()
        assert (refused.status_code, body["reason"]) == (409, Refusal.NOT_EVERYONE_AGREED)
        assert body["choice_url"].startswith(TEST_ISSUER)
        assert retried.status_code == 200
        assert occupants(skat, table_id) == ["person", "agent", "person"]

    def test_is_refused_without_a_link_while_no_list_is_valid_and_sits_at_a_table_without_an_agent(
        self, skat, served, agent, owner, table_id
    ):
        stranger, _ = skat.member()
        other_table = skat.create(owner[0], command_id="command-other").json()["id"]
        agent.sit_down(table_id, 2)
        served.lapse()

        refused = sit(skat, stranger, table_id, 3)
        sat = sit(skat, stranger, other_table, 2)

        assert (refused.status_code, refused.json()) == (
            409,
            {"reason": Refusal.NO_SHARING_LIST, "holder_name": None},
        )
        assert sat.status_code == 200


class TestAnAgentRefusedWhereAPersonSits:
    @pytest.fixture
    def stranger(self, skat, table_id):
        """A person who has not said yes, seated at the table."""
        headers, account = skat.member()
        assert sit(skat, headers, table_id, 2).status_code == 200
        return account

    def test_by_sit_down_without_a_link_and_sits_once_she_has_said_yes(self, skat, served, agent, table_id, stranger):
        refused = agent.sit_down(table_id, 3)
        served.yes.add(stranger.id)
        sat = agent.sit_down(table_id, 3, command_id="agent-sit-0002")

        assert (refused.is_error, refused.json()) == (
            True,
            {"reason": Refusal.NOT_EVERYONE_AGREED, "holder_name": None},
        )
        assert not sat.is_error, sat.text
        assert occupants(skat, table_id) == ["person", "person", "agent"]

    def test_by_sit_down_where_she_only_watches(self, skat, agent, table_id):
        stranger, _ = skat.member()

        with streams_of(skat, table_id, [(stranger, None)]):
            refused = agent.sit_down(table_id, 2)

        assert (refused.is_error, refused.json()["reason"]) == (True, Refusal.NOT_EVERYONE_AGREED)
        assert occupants(skat, table_id) == ["person", None, None]

    def test_by_sit_down_while_no_list_is_valid(self, skat, served, agent, table_id):
        served.lapse()

        refused = agent.sit_down(table_id, 2)

        assert (refused.is_error, refused.json()["reason"]) == (True, Refusal.NO_SHARING_LIST)

    def test_by_an_accept_that_ends_the_invitation(self, skat, agent, owner, table_id, stranger):
        offer = write_invitation(skat, agent, table_id, owner)

        with streams_of(skat, table_id, [(owner[0], None)]):
            refused = agent.accept(table_id, offer)
            standings = json.loads(agent.standing())["standings"]

        assert (refused.is_error, refused.json()) == (True, NOT_EVERYONE_AGREED)
        assert (occupants(skat, table_id), standings) == (["person", "person", None], [])

    def test_by_an_accept_that_leaves_the_invitation_standing_while_no_list_is_valid(
        self, skat, served, agent, owner, table_id
    ):
        offer = write_invitation(skat, agent, table_id, owner)
        served.lapse()

        with streams_of(skat, table_id, [(owner[0], None)]):
            refused = agent.accept(table_id, offer)
            standings = json.loads(agent.standing())["standings"]

        assert (refused.is_error, refused.json()) == (True, NO_SHARING_LIST)
        assert [standing["state"] for standing in standings] == ["invited"]


class TestAPersonKnownYesAndAnAgentSitTogether:
    def test_the_agent_sits_by_an_accept_and_a_person_known_yes_sits_where_it_sits(
        self, skat, served, agent, owner, table_id
    ):
        offer = write_invitation(skat, agent, table_id, owner)
        with streams_of(skat, table_id, [(owner[0], None)]):
            accepted = agent.accept(table_id, offer)
        companion, account = skat.member()
        served.yes.add(account.id)

        companion_sat = sit(skat, companion, table_id, 3)

        assert not accepted.is_error, accepted.text
        assert companion_sat.status_code == 200
        assert occupants(skat, table_id) == ["person", "agent", "person"]
