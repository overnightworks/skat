"""An agent's lease lives in the store the pods share. A lapse is handed to one pod, which stores the agent's leave at
each table it sits at and notes who is present there unless the lease runs again; a lease the pod has not seen starts
the acts that clear the agent's holds; a failure or a stopped presence raises, so the lapse comes back.
"""

import asyncio
from contextlib import asynccontextmanager

import pytest
from agents.mcp_server import PlaceStoreError
from agents.mcp_server.redis_place_store import CLAIM_FOR
from agents.member import LEASE_SECONDS
from agents.turn import Principal
from logline import Outcome

from skat.web.presence import CHAIR_RELEASE_RETRY_SECONDS, ROSTER_READ_FAILED_EVENT
from skat.web.presence_line import EVENT, PresenceTimer
from skat.web.presence_roster import SEEN_FOR_SECONDS, PresenceStoppedError, SeenGenerations
from skat.web.presence_timers import HOLD_SWEEP_EVERY_SECONDS
from tests.support.idle_presence import AGENT_FACTS, AGENT_ISSUER
from tests.support.log_lines import lines_of, logged
from tests.web.support.presence import OTHER_TABLE, TABLE, Notes, presence_on, run

AGENT = "agent"
PRINCIPAL = Principal(iss=AGENT_ISSUER, sub=AGENT)
TABLES = [TABLE, OTHER_TABLE]
UNREACHABLE = ConnectionError("redis is unreachable")


async def seated_at_both(_account_id):
    return TABLES


@pytest.fixture
def notes():
    return Notes()


@pytest.fixture
def presence(holding_with, notes):
    return holding_with(seated_at_both, note=notes.note)


@asynccontextmanager
async def handing_over(presence):
    """The presence's handler of the agents' lapses, serving once the service has started."""
    async with presence.serving_agent_leases():
        await asyncio.sleep(0)
        yield


async def renewed_again(record):
    await record.renew(PRINCIPAL, AGENT_FACTS)


async def lost_its_data(record):
    record.lost_its_data = True


def lapse_after_another_pod_renewed(presence, agent_record, time):
    """A lease another pod renewed ends unrenewed, and its lapse reaches this pod."""

    async def scenario():
        async with handing_over(presence):
            await agent_record.renew(PRINCIPAL, AGENT_FACTS)
            await time.advance(LEASE_SECONDS)

    run(scenario())


def noted_tables(notes):
    return [table_id for table_id, _streams in notes.calls]


class TestALapse:
    def test_stores_the_leave_and_notes_who_is_present_at_every_table_the_agent_sits_at(
        self, presence, agent_record, time, holds, notes
    ):
        lapse_after_another_pod_renewed(presence, agent_record, time)

        assert (holds.lapsed, holds.left, noted_tables(notes)) == ([(TABLE, AGENT), (OTHER_TABLE, AGENT)], [], TABLES)

    def test_waits_for_the_end_of_the_lease(self, presence, agent_record, time, holds):
        async def scenario():
            async with handing_over(presence):
                await agent_record.renew(PRINCIPAL, AGENT_FACTS)
                await time.advance(LEASE_SECONDS - 1)

        run(scenario())

        assert holds.lapsed == []

    @pytest.mark.parametrize(
        "back",
        [
            pytest.param(renewed_again, id="the lease runs again under a new generation"),
            pytest.param(lost_its_data, id="the store lost its data and reads the lease as held"),
        ],
    )
    def test_stores_nothing_for_an_agent_whose_lease_runs_again_when_the_lapse_is_handed_over(
        self, presence, agent_record, time, holds, notes, back
    ):
        agent_record.holds_lapses = True

        async def scenario():
            async with handing_over(presence):
                await agent_record.renew(PRINCIPAL, AGENT_FACTS)
                await time.advance(LEASE_SECONDS)
                await back(agent_record)
                await agent_record.hand_over()

        run(scenario())

        assert (holds.lapsed, notes.calls, agent_record.lapses) == ([], [], [])

    def test_that_fails_to_store_raises_and_comes_back_after_the_claim_with_every_table_stored(
        self, presence, agent_record, time, holds
    ):
        holds.leave_failures = [UNREACHABLE]

        async def scenario():
            async with handing_over(presence):
                await agent_record.renew(PRINCIPAL, AGENT_FACTS)
                await time.advance(LEASE_SECONDS)
                failed_first = (list(agent_record.handler_failures), list(holds.lapsed))
                await time.advance(CLAIM_FOR.total_seconds())
                return failed_first

        failed_first = run(scenario())

        assert (failed_first, holds.lapsed) == (([UNREACHABLE], []), [(TABLE, AGENT), (OTHER_TABLE, AGENT)])

    def test_that_fails_to_note_raises_so_it_comes_back(self, presence, agent_record, time, notes):
        notes.failures = [UNREACHABLE]

        async def scenario():
            async with handing_over(presence):
                await agent_record.renew(PRINCIPAL, AGENT_FACTS)
                await time.advance(LEASE_SECONDS)
                await time.advance(CLAIM_FOR.total_seconds())

        run(scenario())

        assert (agent_record.handler_failures, noted_tables(notes)) == ([UNREACHABLE], TABLES)

    def test_meeting_a_stopped_presence_raises_so_it_comes_back_on_a_pod_that_runs(self, presence, agent_record, time):
        agent_record.holds_lapses = True

        async def scenario():
            async with handing_over(presence):
                await agent_record.renew(PRINCIPAL, AGENT_FACTS)
                await time.advance(LEASE_SECONDS)
                presence.stop()
                await agent_record.hand_over()

        run(scenario())

        assert [type(failure) for failure in agent_record.handler_failures] == [PresenceStoppedError]

    def test_writes_its_line_with_the_tables_it_stored(self, presence, agent_record, time, capsys):
        with logged(capsys) as lines:
            lapse_after_another_pod_renewed(presence, agent_record, time)

        (line,) = [each for each in lines_of(lines, EVENT) if each["timer"] == PresenceTimer.LEASE_LAPSE]
        assert (line["outcome"], line["table_count"]) == (Outcome.OK, len(TABLES))

    def test_writes_its_failure_by_type_and_never_the_account(self, presence, agent_record, time, holds, capsys):
        holds.leave_failures = [ConnectionError(AGENT)]

        with logged(capsys) as lines:
            lapse_after_another_pod_renewed(presence, agent_record, time)

        (line,) = [each for each in lines_of(lines, EVENT) if each["timer"] == PresenceTimer.LEASE_LAPSE]
        assert (line["outcome"], line["level"], AGENT in str(line)) == (Outcome.FAILED, "warning", False)


class TestAStart:
    def test_a_generation_this_pod_has_not_seen_clears_the_holds_wakes_and_notes_every_table_and_asks_for_the_deal(
        self, presence, time, holds, deals, notes
    ):
        run(presence.agent_heard(AGENT, AGENT_FACTS))
        run(time.advance(0))

        assert (holds.cleared, noted_tables(notes), deals.paused) == (
            [(TABLE, AGENT), (OTHER_TABLE, AGENT)],
            TABLES,
            TABLES,
        )

    def test_a_running_lease_another_pod_renewed_is_a_start_for_this_pod_too(self, presence, agent_record, time, holds):
        run(agent_record.renew(PRINCIPAL, AGENT_FACTS))

        run(presence.agent_heard(AGENT, AGENT_FACTS))
        run(time.advance(0))

        assert holds.cleared == [(TABLE, AGENT), (OTHER_TABLE, AGENT)]

    def test_the_generation_this_pod_saw_last_starts_nothing_again(self, presence, time, holds):
        run(presence.agent_heard(AGENT, AGENT_FACTS))
        run(time.advance(0))
        holds.cleared.clear()

        run(presence.agent_heard(AGENT, AGENT_FACTS))
        run(time.advance(0))

        assert holds.cleared == []

    def test_a_start_that_a_later_generation_replaced_before_it_was_settled_acts_once(
        self, presence, agent_record, time, holds
    ):
        run(presence.agent_heard(AGENT, AGENT_FACTS))
        agent_record.lose_leases()
        run(presence.agent_heard(AGENT, AGENT_FACTS))
        run(time.advance(0))

        assert holds.cleared == [(TABLE, AGENT), (OTHER_TABLE, AGENT)]

    def test_a_failed_renewal_raises_and_writes_nothing(self, presence, agent_record, time, holds, deals, notes):
        agent_record.renewing_fails = [PlaceStoreError("the store does not answer")]

        hearing = presence.agent_heard(AGENT, AGENT_FACTS)

        with pytest.raises(PlaceStoreError):
            run(hearing)
        run(time.advance(CHAIR_RELEASE_RETRY_SECONDS))

        assert (holds.cleared, notes.calls, deals.paused) == ([], [], [])


class TestASeating:
    def test_where_a_lease_runs_notes_who_is_present(self, presence, agent_record, time, notes):
        run(agent_record.renew(PRINCIPAL, AGENT_FACTS))

        presence.chair_taken(TABLE)
        run(time.advance(0))

        assert noted_tables(notes) == [TABLE]

    def test_while_the_lease_roster_cannot_be_read_notes_nothing_and_logs_the_failure(
        self, presence, agent_record, time, notes, capsys
    ):
        run(agent_record.renew(PRINCIPAL, AGENT_FACTS))
        agent_record.reading_fails = [UNREACHABLE]

        with logged(capsys) as lines:
            presence.chair_taken(TABLE)
            run(time.advance(0))

        assert (notes.calls, len(lines_of(lines, ROSTER_READ_FAILED_EVENT))) == ([], 1)


class TestTheGenerationsAPodKeeps:
    def test_an_entry_goes_a_lease_span_after_its_latest_renewal(self):
        now = [0.0]
        seen = SeenGenerations(lambda: now[0])
        seen.starts("anna", "generation-1")
        now[0] = SEEN_FOR_SECONDS - 1
        again = seen.starts("anna", "generation-1")
        now[0] += SEEN_FOR_SECONDS - 1

        still_seen = seen.holds("anna", "generation-1")
        seen.starts("ben", "generation-2")
        now[0] += 2
        seen.starts("cleo", "generation-3")

        assert (again, still_seen, seen.holds("anna", "generation-1"), seen.holds("cleo", "generation-3")) == (
            False,
            True,
            False,
            True,
        )


class TestAnUnsettledAgentRoster:
    @pytest.fixture
    def due(self, holds, agent_record, time, presence):
        agent_record.settled = False
        holds.due_now = [(TABLE, AGENT)]
        presence.start_sweeps()

    def test_a_freeing_for_an_agent_it_lists_drops_the_hold_and_keeps_the_chair(
        self, presence, agent_record, time, holds, due
    ):
        run(agent_record.renew(PRINCIPAL, AGENT_FACTS))

        run(time.advance(HOLD_SWEEP_EVERY_SECONDS))

        assert (holds.outcomes, holds.due_now) == ([False], [])

    def test_a_freeing_for_an_agent_it_does_not_list_waits_and_keeps_the_hold(self, time, holds, due):
        run(time.advance(HOLD_SWEEP_EVERY_SECONDS))

        assert (holds.outcomes, holds.due_now) == ([], [(TABLE, AGENT)])


class TestTheReconcile:
    @pytest.fixture
    def unstamped(self):
        class Unstamped:
            def __init__(self):
                self.tables = [TABLE]
                self.failures = []
                self.reads = 0
                self.during_read = None

            async def __call__(self):
                self.reads += 1
                if self.during_read is not None:
                    self.during_read()
                if self.failures:
                    raise self.failures.pop(0)
                return list(self.tables)

        return Unstamped()

    @pytest.fixture
    def reconciling(self, time, holds, deals, ends, notes, unstamped):
        return presence_on(time, holds, deals, ends, note=notes.note, unstamped=unstamped)

    def test_notes_each_unstamped_undealt_table_every_time_it_runs(self, reconciling, time, notes):
        reconciling.note_unstamped_tables_soon()
        run(time.advance(0))
        reconciling.note_unstamped_tables_soon()
        run(time.advance(0))

        assert noted_tables(notes) == [TABLE, TABLE]

    def test_reads_again_after_a_failed_read(self, reconciling, time, notes, unstamped):
        unstamped.failures = [UNREACHABLE]

        reconciling.note_unstamped_tables_soon()
        run(time.advance(0))
        failed = list(notes.calls)
        run(time.advance(CHAIR_RELEASE_RETRY_SECONDS))

        assert (failed, noted_tables(notes)) == ([], [TABLE])

    def test_reads_nothing_again_after_a_read_that_failed_as_the_presence_stopped(self, reconciling, time, unstamped):
        unstamped.failures = [UNREACHABLE]
        unstamped.during_read = reconciling.stop

        reconciling.note_unstamped_tables_soon()
        run(time.advance(0))
        run(time.advance(CHAIR_RELEASE_RETRY_SECONDS))

        assert unstamped.reads == 1
