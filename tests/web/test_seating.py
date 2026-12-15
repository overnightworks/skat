"""A person not known to have said yes to agents and an agent never share a table: her sit is refused where an agent
sits, an agent's sit, accept and call are refused where she sits, and a person known yes and an agent sit together.
"""

import json

import pytest
from agents.calling import ControlRefusal, InviteRefusal
from agents.member import AcceptInvitationRefusal, AcceptInvitationRefused

from skat.table.records import Refusal
from tests.support.sign_in_settings import TEST_ISSUER
from tests.web.support.agent import owners_agent, owners_table, write_invitation
from tests.web.support.calling import (
    CallingTable,
    call,
    invitations_of,
    listening,
    offer_of,
    only_row,
    person,
    read_control,
)
from tests.web.support.sharing import ServedList
from tests.web.support.skat import running_skat, streams_of


@pytest.fixture
def served():
    return ServedList()


@pytest.fixture
def skat(hold, issuer, time, served):
    yield from running_skat(hold, issuer, time, pod={"sharing_list": served})


@pytest.fixture
def owner(skat, served):
    """The person who opens the table and the agent works for, who said yes to agents."""
    member = skat.member()
    served.yes.add(member[1].id)
    return member


agent = pytest.fixture(name="agent")(owners_agent)
table_id = pytest.fixture(name="table_id")(owners_table)


def refused_with(reason):
    return AcceptInvitationRefused(refused=reason).model_dump(mode="json")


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

        refused = skat.sat_down(stranger, table_id, 3)
        served.yes.add(account.id)
        retried = skat.sat_down(stranger, table_id, 3)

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

        refused = skat.sat_down(stranger, table_id, 3)
        sat = skat.sat_down(stranger, other_table, 2)

        assert (refused.status_code, refused.json()) == (
            409,
            {"reason": Refusal.NO_SHARING_LIST, "holder_name": None},
        )
        assert sat.status_code == 200


def a_stranger_sits(skat, table_id):
    """A person who has not said yes, seated at the table; returns her account."""
    headers, account = skat.member()
    assert skat.sat_down(headers, table_id, 2).status_code == 200
    return account


class TestAnAgentRefusedWhereAPersonSits:
    @pytest.fixture
    def stranger(self, skat, table_id):
        return a_stranger_sits(skat, table_id)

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

    def test_by_an_invitation_written_while_she_sits(self, skat, agent, owner, table_id, stranger):
        written = write_invitation(skat, agent, table_id, owner)

        assert (written, invitations_of(agent)) == (InviteRefusal.NOT_EVERYONE_AGREED, [])

    def test_by_an_accept_that_ends_the_invitation(self, skat, agent, owner, table_id):
        offer = write_invitation(skat, agent, table_id, owner)
        a_stranger_sits(skat, table_id)

        with streams_of(skat, table_id, [(owner[0], None)]):
            refused = agent.accept(table_id, offer)
            standings = json.loads(agent.standing())["standings"]

        assert (refused.is_error, refused.json()) == (True, refused_with(AcceptInvitationRefusal.NOT_EVERYONE_AGREED))
        assert (occupants(skat, table_id), standings) == (["person", "person", None], [])

    def test_by_an_accept_that_leaves_the_invitation_standing_while_no_list_is_valid(
        self, skat, served, agent, owner, table_id
    ):
        offer = write_invitation(skat, agent, table_id, owner)
        a_stranger_sits(skat, table_id)
        served.lapse()

        with streams_of(skat, table_id, [(owner[0], None)]):
            refused = agent.accept(table_id, offer)
            standings = json.loads(agent.standing())["standings"]

        assert (refused.is_error, refused.json()) == (True, refused_with(AcceptInvitationRefusal.NO_SHARING_LIST))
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

        companion_sat = skat.sat_down(companion, table_id, 3)

        assert not accepted.is_error, accepted.text
        assert companion_sat.status_code == 200
        assert occupants(skat, table_id) == ["person", "agent", "person"]


@pytest.mark.usefixtures("watching")
class TestACallRefusedWhereAPersonSits(CallingTable):
    @pytest.fixture
    def skat(self, hold, issuer, time, changes, served):
        yield from running_skat(hold, issuer, time, pod={"resource_changes": changes.wired, "sharing_list": served})

    @pytest.fixture
    def felix(self, skat, issuer, served):
        caller = person(skat, issuer)
        served.yes.add(caller.id)
        return caller

    def test_the_agent_keeps_an_available_row_whose_press_answers_the_refusal_and_writes_nothing_until_she_has_said_yes(
        self, skat, issuer, served, felix, table_id
    ):
        with listening(skat, issuer, felix, "Nova", "agent-nova") as nova:
            key = only_row(skat, felix, table_id)["key"]
            stranger = a_stranger_sits(skat, table_id)

            rows = read_control(skat, felix, table_id).json()["rows"]
            refused = call(skat, felix, table_id, key)
            stored_while_refused = invitations_of(nova)
            served.yes.add(stranger.id)
            called = call(skat, felix, table_id, key)

            assert ([(row["key"], row["state"]) for row in rows], stored_while_refused) == ([(key, "available")], [])
            assert (refused.status_code, refused.json()) == (409, {"reason": ControlRefusal.NOT_EVERYONE_AGREED})
            assert (called.status_code, len(invitations_of(nova))) == (200, 1)

    def test_the_call_is_told_to_try_again_while_no_list_is_valid(self, skat, issuer, served, felix, table_id):
        with listening(skat, issuer, felix, "Nova", "agent-nova") as nova:
            key = only_row(skat, felix, table_id)["key"]
            served.lapse()

            rows = read_control(skat, felix, table_id).json()["rows"]
            refused = call(skat, felix, table_id, key)

            assert [(row["key"], row["state"]) for row in rows] == [(key, "available")]
            assert (refused.status_code, refused.json()) == (409, {"reason": ControlRefusal.TRY_AGAIN})
            assert invitations_of(nova) == []

    def test_an_accept_refused_as_not_everyone_agreed_shows_the_caller_the_row_ended_so_that_keeps_its_call_again_key(
        self, skat, issuer, felix, table_id
    ):
        with listening(skat, issuer, felix, "Nova", "agent-nova") as nova:
            key = only_row(skat, felix, table_id)["key"]
            call(skat, felix, table_id, key)
            offer = offer_of(nova)
            a_stranger_sits(skat, table_id)

            refused = nova.accept(table_id, offer)
            rows = read_control(skat, felix, table_id).json()["rows"]

            assert refused.json() == refused_with(AcceptInvitationRefusal.NOT_EVERYONE_AGREED)
            assert [(row["key"], row["state"], row["outcome"], row["may_call_again"]) for row in rows] == [
                (key, "ended", "not-everyone-agreed", True)
            ]
