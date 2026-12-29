"""A pod that dies without a word loses its people from every other pod's count once their leases run out, and not
before: the watcher of the killed pod stays counted while its lease runs. A test that loses its connection to a
process learns from the error what became of that process.
"""

import signal
import time
from contextlib import suppress

import httpx2
import pytest

from skat.web.constants import HEALTH_PATH
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.support.pods import POD_TIMERS
from tests.support.polling import poll_until

pytestmark = pytest.mark.integration

# What a loaded runner may add to the sweep.
MARGIN_SECONDS = 10
WITHIN_SECONDS = (
    POD_TIMERS.stream_lease_lasts.total_seconds() + POD_TIMERS.lapse_sweep_every.total_seconds() + MARGIN_SECONDS
)
# The last renewal is up to one renewal interval old when the pod dies, and the lease runs from it.
NOT_BEFORE_SECONDS = (POD_TIMERS.stream_lease_lasts - POD_TIMERS.stream_renewal_every).total_seconds() - 1


def test_a_killed_pods_watcher_is_counted_by_the_other_pod_until_its_lease_runs_out_and_not_longer(pods):
    opener_cookie, _ = pods.member()
    watcher_cookie, _ = pods.member()
    table_id = pods.table_opened_by(pods.first, opener_cookie)
    counted_before = None
    gone_after = None

    with (
        suppress(httpx2.TransportError),
        pods.second.event_stream(
            f"{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}", within_seconds=WITHIN_SECONDS, cookie=watcher_cookie
        ) as events,
    ):
        next(events)
        counted_before = pods.watchers_at(pods.first, table_id, opener_cookie)
        killed = time.monotonic()
        pods.second.kill()
        poll_until(
            lambda: not pods.watchers_at(pods.first, table_id, opener_cookie),
            within=WITHIN_SECONDS,
            what="the killed pod's watcher's uncounting",
        )
        gone_after = time.monotonic() - killed

    assert counted_before == 1
    assert gone_after is not None
    assert gone_after >= NOT_BEFORE_SECONDS


def the_note_on(lost: pytest.ExceptionInfo[httpx2.TransportError]) -> str:
    (note,) = lost.value.__notes__
    return note


def test_a_request_to_a_process_that_is_gone_fails_with_its_exit_status_and_the_end_of_its_log(fresh_pods):
    fresh_pods.second.kill()

    with pytest.raises(httpx2.ConnectError) as lost:
        fresh_pods.second.request("GET", HEALTH_PATH)

    assert f"exit status {-signal.SIGKILL}" in the_note_on(lost)
    assert fresh_pods.second.output().splitlines()[-1] in the_note_on(lost)


def test_a_stream_opened_on_a_process_that_is_gone_fails_with_its_exit_status(fresh_pods):
    fresh_pods.second.kill()

    with (
        pytest.raises(httpx2.ConnectError) as lost,
        fresh_pods.second.event_stream(HEALTH_PATH, within_seconds=WITHIN_SECONDS),
    ):
        pass

    assert f"exit status {-signal.SIGKILL}" in the_note_on(lost)


def test_a_stream_whose_process_goes_while_it_is_read_fails_with_its_exit_status(fresh_pods):
    cookie, _ = fresh_pods.member()
    path = fresh_pods.events_path(fresh_pods.table_opened_by(fresh_pods.first, cookie))

    def read_on_after_the_kill() -> None:
        with fresh_pods.second.event_stream(path, within_seconds=WITHIN_SECONDS, cookie=cookie) as events:
            next(events)
            fresh_pods.second.kill()
            list(events)

    with pytest.raises(httpx2.RemoteProtocolError) as lost:
        read_on_after_the_kill()

    assert f"exit status {-signal.SIGKILL}" in the_note_on(lost)


def test_a_stream_that_times_out_on_a_running_process_says_that_it_still_runs(fresh_pods):
    cookie, _ = fresh_pods.member()
    path = fresh_pods.events_path(fresh_pods.table_opened_by(fresh_pods.first, cookie))

    with (
        pytest.raises(httpx2.ReadTimeout) as lost,
        fresh_pods.second.event_stream(path, within_seconds=1, cookie=cookie) as events,
    ):
        list(events)

    assert "still runs" in the_note_on(lost)
