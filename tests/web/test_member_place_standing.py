"""An agent at a dealt table that cannot move without a person reads its standing as paused: which tables hold the
agent busy follows who streams at them, as the agent's standing and the reply of its accept tell it through /mcp.
"""

import json

import pytest
from agents.member import STANDING_URI

from tests.support.in_memory_leases import InMemoryLeases
from tests.web.support.agent import Agent, write_invitation
from tests.web.support.playing import FOREHAND
from tests.web.support.skat import running_skat, streams_of

OTHER_AGENT_SUBJECTS = ("agent-two-subject", "agent-three-subject")
ROSTER_LOST = ConnectionError("the roster does not answer")


@pytest.fixture
def leases():
    return InMemoryLeases()


@pytest.fixture
def skat(hold, issuer, time, leases):
    yield from running_skat(hold, issuer, time, pod={"stream_leases": leases})


@pytest.fixture
def owner(skat):
    """The person the agents work for: their headers and account."""
    return skat.member()


@pytest.fixture
def agent(skat, issuer, owner):
    return Agent(skat, issuer, agent_owner=owner[1].id)


@pytest.fixture
def other_person(skat):
    return skat.member()


@pytest.fixture
def dealt_table(skat, agent, owner, other_person):
    """The owner holds chair 1, another person chair 2 and the agent chair 3: the last sit dealt the hand."""
    table_id = skat.create(owner[0]).json()["id"]
    skat.sit(other_person[0], table_id, 2)
    agent.sit_down(table_id, 3)
    return table_id


def states_of(agent):
    return [standing["state"] for standing in json.loads(agent.standing())["standings"]]


def streaming(skat, table_id, *people):
    return streams_of(skat, table_id, [(headers, None) for headers, _ in people])


class TestADealtTableThatCannotMoveWithoutAPerson:
    def test_stays_active_while_a_seated_person_streams(self, skat, agent, owner, dealt_table):
        with streaming(skat, dealt_table, owner):
            assert states_of(agent) == ["active"]

    def test_is_paused_while_no_seated_person_streams(self, agent, dealt_table):
        assert states_of(agent) == ["paused"]

    def test_is_paused_while_only_a_person_without_a_chair_streams(self, skat, agent, dealt_table):
        watcher = skat.member()

        with streaming(skat, dealt_table, watcher):
            assert states_of(agent) == ["paused"]

    def test_is_paused_for_the_last_person_to_stand_up_who_goes_on_watching(
        self, skat, agent, owner, other_person, dealt_table
    ):
        with streaming(skat, dealt_table, owner):
            skat.stand(other_person[0], dealt_table)
            skat.stand(owner[0], dealt_table)

            assert states_of(agent) == ["paused"]

    def test_stays_active_while_the_person_who_stood_up_leaves_the_other_seated_person_streaming(
        self, skat, agent, owner, other_person, dealt_table
    ):
        with streaming(skat, dealt_table, other_person):
            skat.stand(owner[0], dealt_table)

            assert states_of(agent) == ["active"]

    def test_stays_active_when_every_chair_is_held_by_an_agent(self, skat, issuer, agent, owner):
        table_id = skat.create(owner[0]).json()["id"]
        skat.stand(owner[0], table_id)
        agents = [agent] + [Agent(skat, issuer, subject, agent_owner=owner[1].id) for subject in OTHER_AGENT_SUBJECTS]
        for seat, seated in enumerate(agents, start=1):
            assert not seated.sit_down(table_id, seat).is_error

        assert [states_of(each) for each in agents] == [["active"]] * 3


class TestAnUnknownRoster:
    def test_leaves_the_standing_active_while_the_roster_cannot_be_read(self, agent, leases, dealt_table):
        leases.reading_fails.append(ROSTER_LOST)

        assert states_of(agent) == ["active"]
        assert states_of(agent) == ["paused"]

    def test_leaves_the_standing_active_while_the_roster_is_unsettled_and_lists_no_seated_person(
        self, agent, leases, dealt_table
    ):
        leases.settled = False

        assert states_of(agent) == ["active"]

        leases.settled = True

        assert states_of(agent) == ["paused"]


class TestTheAcceptReply:
    @pytest.fixture
    def accepting(self, skat, agent, owner, dealt_table):
        """The agent stood up from its chair at the dealt table and holds an invitation to it."""
        agent.stand_up(dealt_table)
        return write_invitation(skat, agent, dealt_table, owner)

    def test_reports_the_state_the_standing_then_reads_when_the_table_waits_for_a_person(
        self, skat, agent, owner, other_person, dealt_table, accepting
    ):
        skat.stand(owner[0], dealt_table)

        with streaming(skat, dealt_table, owner):
            accepted = agent.accept(dealt_table, accepting)
            read_after = states_of(agent)

        assert not accepted.is_error, accepted.text
        assert (accepted.json()["state"], read_after) == ("paused", ["paused"])

    def test_reports_active_when_a_seated_person_streams(self, skat, agent, owner, dealt_table, accepting):
        with streaming(skat, dealt_table, owner):
            accepted = agent.accept(dealt_table, accepting)
            read_after = states_of(agent)

        assert not accepted.is_error, accepted.text
        assert (accepted.json()["state"], read_after) == ("active", ["active"])


def standing_told(events):
    """Waits for the change of the stream that names the standing, skipping the views a commit raises."""
    while events.next_uri() != STANDING_URI:
        pass


class TestAPersonSittingOrStandingTellsTheSeatedAgents:
    def test_the_standing_changes_when_the_last_seated_person_who_streams_stands_up_and_sits_down_again(
        self, skat, sdk, agent, owner, dealt_table
    ):
        with streaming(skat, dealt_table, owner), sdk.connected() as session, session.listening() as events:
            before = states_of(agent)
            skat.stand(owner[0], dealt_table)
            standing_told(events)
            stood = states_of(agent)
            skat.sit(owner[0], dealt_table, 1)
            standing_told(events)
            sat = states_of(agent)

        assert (before, stood, sat) == (["active"], ["paused"], ["active"])

    def test_an_agent_sitting_down_tells_the_agents_already_seated(self, skat, issuer, sdk, agent, owner, dealt_table):
        skat.stand(owner[0], dealt_table)
        late = Agent(skat, issuer, OTHER_AGENT_SUBJECTS[0], agent_owner=owner[1].id)
        offer = write_invitation(skat, late, dealt_table, owner)

        with streaming(skat, dealt_table, owner), sdk.connected() as session, session.listening() as events:
            accepted = late.accept(dealt_table, offer)
            standing_told(events)

        assert not accepted.is_error, accepted.text


class TestASeatedPersonsStreamTellsTheSeatedAgents:
    @pytest.fixture(autouse=True)
    def lapses_are_queued(self, leases):
        leases.queues_lapses = True

    def test_the_standing_is_paused_once_every_seated_persons_stream_ends_and_active_when_one_arrives(
        self, skat, sdk, agent, owner, dealt_table
    ):
        with sdk.connected() as session, session.listening() as events:
            with streaming(skat, dealt_table, owner):
                standing_told(events)
                arrived = states_of(agent)
            standing_told(events)
            ended = states_of(agent)
            with streaming(skat, dealt_table, owner):
                standing_told(events)
                returned = states_of(agent)

        assert (arrived, ended, returned) == (["active"], ["paused"], ["active"])

    def test_the_agent_whose_turn_is_due_finds_its_view_awaiting_it_when_a_seated_person_returns(
        self, skat, sdk, agent, middlehand_auction
    ):
        table = middlehand_auction
        with (
            sdk.connected() as session,
            session.listening() as events,
            streams_of(skat, table.table_id, [(table.at[FOREHAND], None)]),
        ):
            standing_told(events)
            returned = (states_of(agent), agent.view(table.table_id)["awaits_you"])

        assert returned == (["active"], True)
