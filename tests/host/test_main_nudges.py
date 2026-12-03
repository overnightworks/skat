"""A table's wait and its nudges are stored, so two real `skat serve` processes on one database say one thing: the
minute counts from the stored start, a seat is nudged at most twice whichever process takes the tap, the nudged
person's stream on the other process shows the nudge, and a restart of both forgets none of it.
"""

import json
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from skat.store.tables import PostgresTableTransactions
from skat.table.nudging import NudgeRequest
from skat.table.records import Actor
from skat.table.service import TableService
from tests.support.attendance import streaming

if TYPE_CHECKING:
    from tests.support.pods import Pods

pytestmark = [pytest.mark.postgres, pytest.mark.redis]

MINUTE_AND_MORE = timedelta(seconds=90)
# Well under the stream's heartbeat, which also recovers a lost wake: a change that arrives in this time came by wake.
BEFORE_THE_HEARTBEAT_SECONDS = 5
# The heartbeat's 15 seconds and what a loaded runner may add.
WITHIN_THE_HEARTBEAT_SECONDS = 45


class WaitingTable:
    """Three seated at a dealt table on the first process, each with a cookie, the version they read, the seat the
    table waits for and the two seats that may nudge it.
    """

    def __init__(self, pods: Pods) -> None:
        self.pods = pods
        self.members = [pods.member() for _ in range(3)]
        self.table_id, self.cookies = pods.three_seated(self.members)
        view = pods.table_at(pods.first, self.table_id, self.cookies[0])
        self.version = view["version"]
        self.awaited = view["hand"]["auction"]["turn_seat"]
        self.nudgers = [seat for seat in (1, 2, 3) if seat != self.awaited]

    @contextmanager
    def awaited_connected(self, process):
        """The awaited person has a stream open on `process`: a chair nobody is connected to is away and not nudged."""
        path = self.pods.events_path(self.table_id)
        cookie = self.cookies[self.awaited - 1]
        with process.event_stream(path, within_seconds=WITHIN_THE_HEARTBEAT_SECONDS, cookie=cookie) as events:
            next(events)
            yield

    def nudge(self, process, nudger_seat: int, *, nudges: int):
        return self.pods.nudge(
            process,
            self.cookies[nudger_seat - 1],
            self.table_id,
            seat=self.awaited,
            version=self.version,
            nudges=nudges,
        )

    def nudge_count(self, process) -> int:
        """The count the awaited seat's chair shows, read as the first nudger on `process`."""
        view = self.pods.table_at(process, self.table_id, self.cookies[self.nudgers[0] - 1])
        chair = view["chairs"][self.awaited - 1]
        return 0 if chair["nudge"] is None else chair["nudge"]["nudges"]


@pytest.fixture
def waiting(pods: Pods) -> WaitingTable:
    table = WaitingTable(pods)
    pods.back_date_the_wait(table.table_id, MINUTE_AND_MORE)
    return table


class TestTheMinuteIsStored:
    def test_a_seat_nudges_on_the_process_that_never_served_the_version_after_the_stored_minute(self, waiting):
        with waiting.awaited_connected(waiting.pods.first):
            answered = waiting.nudge(waiting.pods.second, waiting.nudgers[0], nudges=0)

        assert answered.status_code == 200, answered.text

    def test_a_table_that_waited_no_minute_refuses_on_both_processes(self, pods):
        table = WaitingTable(pods)

        with table.awaited_connected(pods.first):
            refused = [
                table.nudge(process, table.nudgers[0], nudges=0).json()["reason"]
                for process in (pods.first, pods.second)
            ]

        assert refused == ["too-early", "too-early"]


class TestOneCountOnBothProcesses:
    def test_the_first_process_shows_the_nudge_the_second_took_and_refuses_what_that_count_forbids(self, waiting):
        first, second = waiting.pods.first, waiting.pods.second
        with waiting.awaited_connected(first):
            took = waiting.nudge(second, waiting.nudgers[0], nudges=0)
            shown = [waiting.nudge_count(process) for process in (first, second)]
            same_count = waiting.nudge(first, waiting.nudgers[1], nudges=0)
            waiting.pods.back_date_the_wait(waiting.table_id, MINUTE_AND_MORE)
            second_nudge = waiting.nudge(first, waiting.nudgers[1], nudges=1)
            third = waiting.nudge(second, waiting.nudgers[0], nudges=2)
            final_count = waiting.nudge_count(second)

        assert took.status_code == 200
        assert shown == [1, 1]
        assert (same_count.status_code, same_count.json()["reason"]) == (409, "already-nudged")
        assert second_nudge.status_code == 200
        assert (third.status_code, third.json()["reason"]) == (409, "already-nudged")
        assert final_count == 2


class TestTheNudgedPersonsStream:
    def stream(self, waiting, process, within):
        return process.event_stream(
            waiting.pods.events_path(waiting.table_id),
            within_seconds=within,
            cookie=waiting.cookies[waiting.awaited - 1],
        )

    def test_on_the_first_process_shows_a_nudge_taken_by_the_second_before_its_heartbeat(self, waiting):
        with self.stream(waiting, waiting.pods.first, BEFORE_THE_HEARTBEAT_SECONDS) as events:
            before = json.loads(next(events))
            waiting.nudge(waiting.pods.second, waiting.nudgers[0], nudges=0)
            after = json.loads(next(events))

        own = after["chairs"][waiting.awaited - 1]["nudge"]
        assert before["chairs"][waiting.awaited - 1]["nudge"] is None
        assert (own["nudges"], own["by_name"] is not None) == (1, True)

    def test_shows_a_nudge_whose_wake_was_lost_at_the_next_heartbeat(self, waiting):
        pods = waiting.pods
        everyone = streaming(account for _, account in waiting.members)
        tables = TableService(PostgresTableTransactions(pods.engine))
        nudger = Actor(waiting.members[waiting.nudgers[0] - 1][1], "Nudger")

        with self.stream(waiting, pods.first, WITHIN_THE_HEARTBEAT_SECONDS) as events:
            json.loads(next(events))
            tables.nudge(nudger, waiting.table_id, NudgeRequest(waiting.version, waiting.awaited, 0), everyone)
            after = json.loads(next(events))

        assert after["chairs"][waiting.awaited - 1]["nudge"]["nudges"] == 1


class TestARestartOfBoth:
    def test_forgets_neither_the_count_nor_the_wait(self, waiting):
        pods = waiting.pods
        with waiting.awaited_connected(pods.first):
            took = waiting.nudge(pods.first, waiting.nudgers[0], nudges=0)
        pods.settle_leases()
        pods.stop_both()
        pods.start_both()

        with waiting.awaited_connected(pods.second):
            counts = [waiting.nudge_count(process) for process in (pods.first, pods.second)]
            too_early = waiting.nudge(pods.second, waiting.nudgers[1], nudges=1)
            pods.back_date_the_wait(waiting.table_id, MINUTE_AND_MORE)
            later = waiting.nudge(pods.second, waiting.nudgers[1], nudges=1)

        assert took.status_code == 200
        assert counts == [1, 1]
        assert (too_early.status_code, too_early.json()["reason"]) == (409, "already-nudged")
        assert later.status_code == 200
