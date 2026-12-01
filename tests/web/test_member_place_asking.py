"""A seat the table waits for is asked again: the agent's view gets a new revision at each deadline, a pulse on its
view's URI wakes the agent to read it, and the table's version never moves for an ask.
"""

from dataclasses import replace
from functools import partial

import pytest
from agents.member import LEASE_SECONDS, STANDING_URI
from structlog.testing import capture_logs

from skat.engine.deal import Position
from skat.table.asking import ASK_AGAIN_AFTER, ASKS_AGAIN, RESTING_REVISION, revision_of
from skat.table.records import EndedTable, Ending, Series, TableId
from skat.web.mcp import AUCTION_BID_TOOL, AUCTION_HOLD_TOOL
from skat.web.nudging import TABLE_NUDGE_SUFFIX
from skat.web.ready import TABLE_READY_SUFFIX
from skat.web.tables import TABLES_PATH
from tests.support.calls import call_facts
from tests.support.played_game import after_the_first_game
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.web.support.agent import SUBJECT, Agent, person_posts, table_of_two_agents_and_a_person, view_uri_of
from tests.web.support.calling import inviting
from tests.web.support.changes import RecordedChanges
from tests.web.support.skat import FakeTime, Skat, account_of, advance, changing_skat, stored

MIDDLEHAND = Position.MIDDLEHAND
OTHER_AGENT_SUBJECT = "other-agent-subject"
TABLE = "a-table"
ACCOUNT = "an-account"
OTHER_ACCOUNT = "another-account"
OWNER = "the-agents-owner"


@pytest.fixture
def changes():
    return RecordedChanges()


skat = pytest.fixture(name="skat")(changing_skat)


def nudge_of(table_id, headers, seat, version, skat):
    """A person's tap of the bell at `seat`, read at `version`."""
    skat.client.cookies.clear()
    return skat.client.post(
        f"{TABLES_PATH}/{table_id}{TABLE_NUDGE_SUFFIX}",
        json={"version": version, "seat": seat, "nudges": 0},
        headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
    )


def nudges_of(skat, table_id):
    """The nudges the stored chairs hold, those of a chair that has none left out."""
    return [chair.nudges for chair in skat.store.tables[table_id].chairs if chair.nudges is not None]


def a_result_stands(table):
    """The agent's table after a played game, the result waiting for each seat that has not continued."""
    table.declared_hand_game()
    table.skat.store.tables[table.table_id] = replace(after_the_first_game(table.record), series=Series(36, 1))
    table.skat.client.cookies.clear()
    return table


class TestASeatTheTableWaitsForIsAskedAgain:
    def test_each_deadline_raises_the_revision_by_one_and_pulses_the_agent_until_the_last_ask(
        self, skat, time, agent, middlehand_auction, pulses
    ):
        table_id = middlehand_auction.table_id
        first = agent.view(table_id)
        version = first["state"]["version"]
        pulses.clear()

        revisions = []
        for _ in range(ASKS_AGAIN):
            advance(skat, time, ASK_AGAIN_AFTER)
            revisions.append(agent.view(table_id))
        advance(skat, time, 10 * ASK_AGAIN_AFTER)
        after_the_last = agent.view(table_id)

        assert first["revision"] == revision_of(version, 0)
        assert [view["revision"] for view in revisions] == [revision_of(version, asks) for asks in (1, 2)]
        assert after_the_last["revision"] == revision_of(version, ASKS_AGAIN)
        assert pulses == [(account_of(skat, agent), view_uri_of(table_id))] * ASKS_AGAIN
        assert [(view["awaits_you"], view["state"]) for view in (*revisions, after_the_last)] == [
            (True, first["state"])
        ] * (ASKS_AGAIN + 1)

    def test_the_wait_starts_at_the_committing_answer_and_not_at_the_agents_first_read(
        self, skat, time, agent, forehand_auction, pulses
    ):
        table = forehand_auction
        table.middlehand_bids()
        advance(skat, time, ASK_AGAIN_AFTER + ASK_AGAIN_AFTER / 2)

        late = agent.view(table.table_id)
        pulses.clear()
        advance(skat, time, ASK_AGAIN_AFTER / 2 - 1)
        before_the_second_ask = list(pulses)
        advance(skat, time, 1)

        assert late["revision"] == revision_of(table.record.version, 1)
        assert (before_the_second_ask, pulses) == ([], [(account_of(skat, agent), view_uri_of(table.table_id))])

    def test_a_seat_the_table_does_not_wait_for_keeps_its_revision_and_is_not_pulsed(
        self, skat, time, agent, forehand_auction, pulses
    ):
        table_id = forehand_auction.table_id
        first = agent.view(table_id)
        pulses.clear()

        advance(skat, time, 10 * ASK_AGAIN_AFTER)

        assert (first["awaits_you"], agent.view(table_id)["revision"], pulses) == (False, RESTING_REVISION, [])

    def test_an_act_of_the_seat_before_the_deadline_starts_the_new_version_afresh_and_the_old_pulse_tells_nobody(
        self, skat, time, agent, middlehand_auction, pulses
    ):
        table = middlehand_auction
        agent.view(table.table_id)
        advance(skat, time, ASK_AGAIN_AFTER - 1)
        assert not agent.take_step(AUCTION_BID_TOOL, table, command_id="agent-bid", value=18).is_error
        moved = agent.view(table.table_id)
        pulses.clear()

        advance(skat, time, 1)

        assert (moved["revision"], pulses) == (RESTING_REVISION, [])

    def test_an_act_of_the_seat_before_the_deadline_with_no_read_after_it_leaves_the_old_pulse_telling_nobody(
        self, skat, time, agent, middlehand_auction, pulses
    ):
        table = middlehand_auction
        agent.view(table.table_id)
        assert not agent.take_step(AUCTION_BID_TOOL, table, command_id="agent-bid", value=18).is_error
        pulses.clear()

        advance(skat, time, 10 * ASK_AGAIN_AFTER)

        assert pulses == []

    def test_an_act_of_another_seat_starts_the_pause_afresh_while_the_seat_still_waits(
        self, skat, time, agent, forehand_auction, pulses
    ):
        table = a_result_stands(forehand_auction)
        agent.view(table.table_id)
        advance(skat, time, ASK_AGAIN_AFTER - 10)
        person_posts(table, TABLE_READY_SUFFIX, MIDDLEHAND, ordinal=1, series=1)
        moved = agent.view(table.table_id)
        pulses.clear()

        advance(skat, time, 10)
        before_the_new_deadline = agent.view(table.table_id)
        advance(skat, time, ASK_AGAIN_AFTER - 10)
        asked = agent.view(table.table_id)

        version = table.record.version
        assert (moved["awaits_you"], before_the_new_deadline["revision"]) == (True, revision_of(version, 0))
        assert (asked["revision"], pulses) == (
            revision_of(version, 1),
            [(account_of(skat, agent), view_uri_of(table.table_id))],
        )


class TestTwoAgentsAtOneTable:
    """The awaited agent opened the table and holds the middlehand chair; the other agent sits at the rearhand's."""

    @pytest.fixture
    def awaited(self, skat, issuer):
        return Agent(skat, issuer, "awaited-agent", agent_name="Mozart")

    # this file's own OTHER_AGENT_SUBJECT
    @pytest.fixture
    def other(self, skat, issuer):
        return Agent(skat, issuer, OTHER_AGENT_SUBJECT, agent_name="Bach")

    @pytest.fixture
    def table_id(self, skat, awaited, other):
        return table_of_two_agents_and_a_person(skat, awaited, skat.member()[0], other)

    def test_the_agent_that_the_table_does_not_wait_for_gets_no_new_revision_and_no_pulse(
        self, skat, time, awaited, other, table_id, pulses
    ):
        views = {each: each.view(table_id) for each in (awaited, other)}
        pulses.clear()

        advance(skat, time, ASK_AGAIN_AFTER)

        assert (views[awaited]["awaits_you"], views[other]["awaits_you"]) == (True, False)
        assert pulses == [(account_of(skat, awaited), view_uri_of(table_id))]
        assert awaited.view(table_id)["revision"] == views[awaited]["revision"] + 1
        assert other.view(table_id)["revision"] == views[other]["revision"]

    def test_an_agent_that_reads_after_a_deadline_has_passed_reads_that_ask_and_is_pulsed_for_the_rest(
        self, skat, time, awaited, other, table_id, pulses
    ):
        version = skat.store.tables[table_id].version
        advance(skat, time, ASK_AGAIN_AFTER + 10)
        pulses.clear()

        late = awaited.view(table_id)
        advance(skat, time, ASK_AGAIN_AFTER)

        assert late["revision"] == revision_of(version, 1)
        assert pulses == [(account_of(skat, awaited), view_uri_of(table_id))] * (ASKS_AGAIN - 1)


def stored_but_for_the_claims(skat):
    """The stored rows with each table's claim of the next pulse left out, which the ask moves."""
    tables, receipts, book = stored(skat)
    return {table_id: replace(table, ask_due_at=None) for table_id, table in tables.items()}, receipts, book


class TestAnAskLeavesTheTableAlone:
    def test_the_tables_version_the_stored_rows_and_the_version_a_command_names_are_as_before(
        self, skat, time, agent, middlehand_auction
    ):
        table = middlehand_auction
        agent.view(table.table_id)
        before = stored_but_for_the_claims(skat)

        advance(skat, time, ASK_AGAIN_AFTER)
        asked = agent.view(table.table_id)
        after_the_ask = stored_but_for_the_claims(skat)
        bid = agent.call(
            AUCTION_BID_TOOL,
            table_id=table.table_id,
            command_id="agent-bid",
            version=asked["state"]["version"],
            value=18,
        )

        assert after_the_ask == before
        assert asked["state"]["version"] == before[0][table.table_id].version
        assert bid.is_error is False


class TestThePulsesAreSwept:
    def test_an_agent_that_never_read_the_version_is_pulsed_at_each_deadline_until_the_last_ask(
        self, skat, time, agent, middlehand_auction, pulses
    ):
        pulses.clear()

        advance(skat, time, 10 * ASK_AGAIN_AFTER)

        assert pulses == [(account_of(skat, agent), view_uri_of(middlehand_auction.table_id))] * ASKS_AGAIN

    def test_stopping_the_presence_cancels_the_sweeps_with_the_other_timers(
        self, skat, time, agent, middlehand_auction, pulses
    ):
        pulses.clear()

        skat.app.state.stop_streams()
        advance(skat, time, 10 * ASK_AGAIN_AFTER)

        assert (time.pending, pulses) == (0, [])


class TestARestartAndALapsedLease:
    def test_a_restart_keeps_the_wait_and_asks_again_at_the_deadline_the_table_had(
        self, skat, issuer, hold, time, agent, middlehand_auction, changes, pulses
    ):
        table_id = middlehand_auction.table_id
        agent.view(table_id)
        advance(skat, time, ASK_AGAIN_AFTER)
        version = agent.view(table_id)["state"]["version"]
        restarted_time = FakeTime(time.now)

        restarted = Skat(
            lambda: hold,
            store=skat.store,
            stores=skat.stores,
            issuer_transports=issuer.transports,
            chair_clock=restarted_time.clock,
            chair_scheduler=restarted_time,
            now=restarted_time.moment,
            resource_changes=changes.wired,
        )
        with restarted.client:
            returned = Agent(restarted, issuer, agent.subject)
            first = returned.view(table_id)
            pulses.clear()
            restarted.client.portal.call(restarted_time.advance, ASK_AGAIN_AFTER)
            asked = returned.view(table_id)

        assert (first["revision"], asked["revision"]) == (revision_of(version, 1), revision_of(version, 2))
        assert pulses == [(account_of(restarted, returned), view_uri_of(table_id))]

    def test_a_restart_keeps_a_nudge_and_answers_a_tap_that_a_page_timed_before_it_without_a_second_nudge(
        self, skat, issuer, hold, time, agent, middlehand_auction, changes
    ):
        table = middlehand_auction
        seat = next(chair["seat"] for chair in agent.read(table.table_id).json()["chairs"] if chair["is_mine"])
        agent.view(table.table_id)
        advance(skat, time, ASK_AGAIN_AFTER)
        version = agent.view(table.table_id)["state"]["version"]
        tap = partial(nudge_of, table.table_id, table.at[Position.REARHAND], seat, version)
        assert tap(skat).status_code == 200
        restarted_time = FakeTime(time.now)

        restarted = Skat(
            lambda: hold,
            store=skat.store,
            stores=skat.stores,
            issuer_transports=issuer.transports,
            chair_clock=restarted_time.clock,
            chair_scheduler=restarted_time,
            now=restarted_time.moment,
            resource_changes=changes.wired,
        )
        with restarted.client:
            returned = Agent(restarted, issuer, agent.subject)
            view = returned.view(table.table_id)
            refused = tap(restarted)

        assert (view["revision"], view["state"].get("nudger") is not None) == (revision_of(version, 2), True)
        assert refused.status_code == 200
        assert [nudges.count for nudges in nudges_of(skat, table.table_id)] == [1]

    def test_an_agent_that_returns_after_its_lease_lapsed_reads_the_asks_due_so_far_and_no_more_than_the_cap(
        self, skat, time, agent, middlehand_auction
    ):
        table_id = middlehand_auction.table_id
        version = agent.view(table_id)["state"]["version"]

        advance(skat, time, LEASE_SECONDS + (ASKS_AGAIN + 3) * ASK_AGAIN_AFTER)

        assert agent.view(table_id)["revision"] == revision_of(version, ASKS_AGAIN)


class TestWhenTheTableEndsThePulseTellsNobody:
    def test_the_deadline_after_the_end_delivers_nothing_on_a_stream_that_is_open(
        self, skat, time, sdk, middlehand_auction
    ):
        """The table is ended in the store with no view read after it: the stream delivers the standing change and
        nothing of the table.
        """
        table_id = middlehand_auction.table_id

        with sdk.connected() as session, session.listening() as events:
            session.view(table_id)
            skat.store.tables[table_id] = EndedTable(
                TableId(table_id), skat.store.tables[table_id].version + 1, Ending.empty(3600)
            )
            advance(skat, time, ASK_AGAIN_AFTER)
            a_standing_change(skat, time)

            assert events.next_uri() == STANDING_URI


class TestAScriptedClientIsAskedAgain:
    def test_a_client_that_makes_no_call_on_its_first_turn_is_woken_again_reads_a_new_revision_and_plays(
        self, skat, time, sdk, forehand_auction
    ):
        table = forehand_auction

        with sdk.connected() as session, session.listening() as events:
            table.middlehand_bids()
            view = events.woken_view(table.table_id)
            advance(skat, time, ASK_AGAIN_AFTER)
            asked = events.woken_view(table.table_id)
            answer = session.call(
                AUCTION_HOLD_TOOL,
                table_id=table.table_id,
                command_id="agent-hold",
                version=asked["state"]["version"],
            )
            moved = session.view(table.table_id)

        assert (view["awaits_you"], asked["awaits_you"], asked["state"]) == (True, True, view["state"])
        assert asked["revision"] == view["revision"] + 1
        assert (answer.is_error, moved["awaits_you"]) == (False, False)


def a_standing_change(skat, time):
    """A change of the agent's standing that nobody's removal explains: an invitation to a table of a member."""
    person = skat.member()
    table_id = skat.create(person[0]).json()["id"]
    skat.client.portal.call(inviting, skat, table_id, call_facts(SUBJECT, OWNER))
    skat.client.cookies.clear()


class TestAPulseThatFails:
    def test_is_logged_by_its_type_and_the_next_read_still_shows_the_ask(
        self, skat, time, agent, middlehand_auction, changes
    ):
        table_id = middlehand_auction.table_id
        version = agent.view(table_id)["state"]["version"]
        changes.failure = ConnectionResetError()

        with capture_logs() as logs:
            advance(skat, time, ASK_AGAIN_AFTER)

        assert [log["error_type"] for log in logs if log["event"] == "member_signal.failed"] == ["ConnectionResetError"]
        assert agent.view(table_id)["revision"] == revision_of(version, 1)
