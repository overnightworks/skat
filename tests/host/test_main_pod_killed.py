"""A pod that dies without a word loses its people from every other pod's count once their leases run out, and not
before: the watcher of the killed pod stays counted while its lease runs.
"""

import time
from contextlib import suppress

import httpx2
import pytest

from skat.store.redis_clients import STREAM_LEASE_LASTS
from skat.web.presence import LAPSE_SWEEP_EVERY, STREAM_RENEWAL_EVERY
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.support.polling import poll_until

pytestmark = [pytest.mark.postgres, pytest.mark.redis]

# What a loaded runner may add to the sweep.
MARGIN_SECONDS = 10
WITHIN_SECONDS = STREAM_LEASE_LASTS.total_seconds() + LAPSE_SWEEP_EVERY.total_seconds() + MARGIN_SECONDS
# The last renewal is up to one renewal interval old when the pod dies, and the lease runs from it.
NOT_BEFORE_SECONDS = (STREAM_LEASE_LASTS - STREAM_RENEWAL_EVERY).total_seconds() - 1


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
