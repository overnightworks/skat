"""A pod that is replaced is stopped with SIGTERM: it ends its streams without an error, and the table goes on at the
other pod.
"""

import json
from typing import TYPE_CHECKING

import httpx2
import pytest
from logline.testing import parse_lines

from skat.web.constants import HEALTH_PATH
from tests.web.support.presence import view_of_version

if TYPE_CHECKING:
    from logline.testing import LogLine

    from tests.support.skat_process import SkatProcess

pytestmark = [pytest.mark.postgres, pytest.mark.redis]

# What a loaded runner may take for a stream's whole life, the other pod's stop included.
WITHIN_SECONDS = 30


def error_lines(process: SkatProcess) -> list[LogLine]:
    return [line for line in parse_lines(process.output(), strict=False) if line["level"] in {"error", "critical"}]


def test_a_stopped_pod_ends_its_stream_cleanly_and_the_table_goes_on_at_the_other_pod(fresh_pods):
    pods = fresh_pods
    table_id, cookies = pods.three_seated()
    path = pods.events_path(table_id)
    with (
        pods.first.event_stream(path, within_seconds=WITHIN_SECONDS, cookie=cookies[0]) as leaving,
        pods.second.event_stream(path, within_seconds=WITHIN_SECONDS, cookie=cookies[1]) as staying,
        pods.second.event_stream(path, within_seconds=WITHIN_SECONDS, cookie=cookies[2]) as also_staying,
    ):
        for stream in (leaving, staying, also_staying):
            next(stream)
        version = pods.table_row(table_id).version

        pods.first.stop()

        # Reading to the end raises where the connection is cut off.
        list(leaving)
        assert error_lines(pods.first) == []
        with pods.second.event_stream(path, within_seconds=WITHIN_SECONDS, cookie=cookies[0]) as returned:
            views = (json.loads(data) for data in returned)
            assert next(views)["version"] == version

            passed = pods.pass_turn(pods.second, table_id, cookies)

            assert passed.status_code == httpx2.codes.OK, passed.text
            assert view_of_version(views, version + 1)["version"] > version

    assert pods.second.request("GET", HEALTH_PATH).status_code == httpx2.codes.OK
    assert error_lines(pods.second) == []
