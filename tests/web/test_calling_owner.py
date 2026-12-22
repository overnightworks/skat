"""An agent's owner calls and sends his own agent away without any group, and another person only with exactly that
owner's group; the chair keeps the owner while the agent sits and loses it with the agent.
"""

import pytest
from agents.calling import ControlRefusal, callers_group

from tests.web.support.agent import Agent
from tests.web.support.calling import (
    CallingTable,
    call,
    chair_two,
    invitations_of,
    listening,
    offer_of,
    only_row,
    person,
    read_control,
    send_away,
)
from tests.web.support.skat import streams_of

NOVA = "agent-nova"


@pytest.fixture
def owner(skat, issuer):
    """A person in no group."""
    return person(skat, issuer)


@pytest.mark.usefixtures("watching")
class TestTheChairKeepsItsAgentsOwner(CallingTable):
    def test_an_agent_that_sits_down_by_itself_holds_its_chair_for_its_owner(self, skat, issuer, felix, table_id):
        with listening(skat, issuer, felix, "Nova", NOVA) as nova:
            nova.sit_down(table_id, 2)

        assert chair_two(skat, table_id).owner_account == felix.id

    def test_an_agent_that_accepts_an_invitation_holds_its_chair_for_its_owner(self, skat, issuer, felix, table_id):
        with listening(skat, issuer, felix, "Nova", NOVA) as nova:
            call(skat, felix, table_id, only_row(skat, felix, table_id)["key"])

            nova.accept(table_id, offer_of(nova))

        assert chair_two(skat, table_id).owner_account == felix.id

    def test_an_agent_that_opens_a_table_holds_its_chair_for_its_owner(self, skat, issuer, felix):
        with listening(skat, issuer, felix, "Nova", NOVA) as nova:
            table_id = nova.open_table().json()["id"]

            assert skat.store.tables[table_id].chairs[0].occupant.owner_account == felix.id

    def test_the_owner_goes_with_the_chair_when_the_agent_is_sent_away(self, skat, issuer, felix, table_id):
        with listening(skat, issuer, felix, "Nova", NOVA) as nova:
            nova.sit_down(table_id, 2)

            send_away(skat, felix, table_id, only_row(skat, felix, table_id)["key"])

        assert chair_two(skat, table_id) is None


class TestAnOwnerInNoGroupSendsHisAgentAway(CallingTable):
    @pytest.fixture
    def seated(self, skat, issuer, felix, table_id, owner):
        """Nova, the agent of `owner`, sits in chair 2, and `owner` has a stream on the table."""
        nova = Agent(skat, issuer, NOVA, agent_owner=owner.id, agent_name="Nova")
        nova.sit_down(table_id, 2)
        with streams_of(skat, table_id, [(owner.headers, None)]):
            yield

    @pytest.mark.usefixtures("seated")
    def test_the_control_is_shown_with_the_row_here_and_the_send_away_opens_the_chair(self, skat, table_id, owner):

        control = read_control(skat, owner, table_id).json()
        (row,) = control["rows"]

        answer = send_away(skat, owner, table_id, row["key"])

        assert (control["shown"], row["name"], row["state"]) == (True, "Nova", "here")
        assert (answer.status_code, chair_two(skat, table_id)) == (200, None)

    @pytest.mark.usefixtures("seated")
    def test_the_answer_is_the_control_he_still_sees_without_the_agent(self, skat, table_id, owner):
        key = only_row(skat, owner, table_id)["key"]

        answer = send_away(skat, owner, table_id, key)

        assert answer.json() == {"shown": False, "full": False, "rows": []}

    @pytest.mark.usefixtures("seated")
    def test_the_owner_retrying_the_same_command_id_is_answered_alike_and_changes_nothing_twice(
        self, skat, table_id, owner
    ):
        key = only_row(skat, owner, table_id)["key"]

        first = send_away(skat, owner, table_id, key, "command-owner-retry")
        after_first = skat.store.tables[table_id]
        second = send_away(skat, owner, table_id, key, "command-owner-retry")

        assert (second.status_code, second.json()) == (first.status_code, first.json())
        assert skat.store.tables[table_id] == after_first

    @pytest.mark.usefixtures("seated")
    def test_the_right_needs_no_group_read_so_an_issuer_that_refuses_it_changes_nothing(
        self, skat, issuer, table_id, owner
    ):
        key = only_row(skat, owner, table_id)["key"]
        issuer.end_sso_session()

        answer = send_away(skat, owner, table_id, key)

        assert (answer.status_code, chair_two(skat, table_id)) == (200, None)

    @pytest.mark.usefixtures("seated")
    def test_another_person_in_no_group_sees_nothing_and_is_refused_not_allowed(self, skat, issuer, table_id, owner):
        key = only_row(skat, owner, table_id)["key"]
        stranger = person(skat, issuer, groups=())

        with streams_of(skat, table_id, [(stranger.headers, None)]):
            control = read_control(skat, stranger, table_id).json()
            answer = send_away(skat, stranger, table_id, key)

        assert control == {"shown": False, "full": False, "rows": []}
        assert (answer.status_code, answer.json()) == (409, {"reason": ControlRefusal.NOT_ALLOWED})
        assert chair_two(skat, table_id).display_name == "Nova"


class TestAnOwnerSeatedWithoutAStreamIsAtTheTable(CallingTable):
    def test_the_control_shows_the_row_here_and_the_send_away_opens_the_chair(self, skat, issuer, table_id, owner):
        Agent(skat, issuer, NOVA, agent_owner=owner.id, agent_name="Nova").sit_down(table_id, 2)
        skat.sit(owner.headers, table_id, 3, command_id="command-owner-sits")
        skat.client.cookies.clear()

        control = read_control(skat, owner, table_id).json()
        (row,) = control["rows"]
        answer = send_away(skat, owner, table_id, row["key"])

        assert (control["shown"], row["state"]) == (True, "here")
        assert (answer.status_code, chair_two(skat, table_id)) == (200, None)


def the_parent_of_the_owners_group(owner_id):
    return callers_group(owner_id).rpartition("/")[0]


def cases(*each):
    """The groups another person than the owner may hold, by the owner's id, with `each` case's expectation."""
    groups = (
        ("the-owners-group", lambda owner_id: (callers_group(owner_id),)),
        ("no-group", lambda owner_id: ()),
        ("another-owners-group", lambda owner_id: (callers_group("another-owner"),)),
        ("the-parent-alone", lambda owner_id: (the_parent_of_the_owners_group(owner_id),)),
        ("a-subgroup", lambda owner_id: (f"{callers_group(owner_id)}/within",)),
        ("an-unrelated-group", lambda owner_id: ("/an-unrelated-group",)),
    )
    return [pytest.param(held, expected, id=name) for (name, held), expected in zip(groups, each, strict=True)]


@pytest.mark.usefixtures("watching")
class TestOnlyExactlyTheOwnersGroupGivesAnotherPersonTheAgent(CallingTable):
    """Another person than the owner, at the table, reads the control or acts on the owner's agent; an act is a crafted
    request, its key from the owner's control, so it reaches the route whatever the person's own control shows.
    """

    @pytest.mark.parametrize(("groups_of", "allowed"), cases(True, False, False, False, False, False))
    @pytest.mark.parametrize("act", ["call", "send-away"])
    def test_the_act_goes_through_for_the_owners_group_alone(
        self, skat, issuer, table_id, owner, groups_of, allowed, act
    ):
        other = person(skat, issuer, groups=groups_of(owner.id))
        with (
            streams_of(skat, table_id, [(owner.headers, None), (other.headers, None)]),
            listening(skat, issuer, owner, "Nova", NOVA) as nova,
        ):
            if act == "send-away":
                nova.sit_down(table_id, 2)
            key = only_row(skat, owner, table_id)["key"]

            acting = call if act == "call" else send_away
            answer = acting(skat, other, table_id, key)

            written = len(invitations_of(nova)) == 1 if act == "call" else chair_two(skat, table_id) is None
        assert (answer.status_code, written) == (200 if allowed else 409, allowed)
        assert allowed or answer.json() == {"reason": ControlRefusal.NOT_ALLOWED}

    @pytest.mark.parametrize(
        ("groups_of", "control"),
        cases((True, ["Nova"]), (False, []), (True, []), (False, []), (False, []), (False, [])),
    )
    def test_the_control_lists_the_agent_for_the_owners_group_and_is_shown_for_any_owners_group(
        self, skat, issuer, table_id, owner, groups_of, control
    ):
        other = person(skat, issuer, groups=groups_of(owner.id))
        with (
            streams_of(skat, table_id, [(owner.headers, None), (other.headers, None)]),
            listening(skat, issuer, owner, "Nova", NOVA),
        ):
            seen = read_control(skat, other, table_id).json()

        assert (seen["shown"], [row["name"] for row in seen["rows"]]) == control
