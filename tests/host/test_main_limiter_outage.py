"""A Redis that goes away takes the limits, the wake channel and the count of who watches with it: a stream that is open
meanwhile ends, because it cannot vouch for who is present, while new requests are refused and the pod stays up."""

import json
from contextlib import suppress
from dataclasses import replace
from functools import partial
from http import HTTPStatus

import httpx2
import pytest
from webauth.config import installed_web_auth_config

from skat.host.app import create_app
from skat.table.records import Actor, CreateTable, SitDown
from skat.web.constants import ACCOUNT_PATH, HEALTH_PATH
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.support.attendance import streaming
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import in_memory_tables
from tests.support.held_roster import HeldRosterReads
from tests.support.in_memory_stores import UnusedWebPushSubscriptions, in_memory_stores
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.redis import pod_links
from tests.support.running_server import STARTED_WITHIN_SECONDS, started_server
from tests.support.signed_in import signed_in_member
from tests.support.skat_issuer import discovery_calls
from tests.support.skat_process import LOOPBACK, free_port, unnamed_event_data

pytestmark = pytest.mark.redis

# Short, so that a stream whose state changed shows the change within a moment of the next heartbeat.
HEARTBEAT_SECONDS = 0.2


def events_after_redis_is_cut(events, roster, redis, change) -> list[str]:
    """What an open stream still sends once Redis is cut and `change` has been made behind its back."""
    # The stream's own arrival wake comes back from Redis and starts a read; one whose roster read passed
    # before the cut would rightly show the change, so the cut waits until the stream's next read waits for it.
    roster.hold()
    assert roster.held.wait(STARTED_WITHIN_SECONDS)
    redis.sever()
    change()
    roster.release()
    after: list[str] = []
    with suppress(httpx2.TransportError):
        after.extend(events)
    return after


def test_a_stream_open_when_the_limits_fail_ends_without_a_view_while_new_requests_get_a_503_and_health_answers(
    sign_in_settings, redis_url, relay_in_front_of
):
    settings = sign_in_settings(host=LOOPBACK, port=free_port()).settings
    stores = in_memory_stores()
    tables = in_memory_tables()
    redis = relay_in_front_of(redis_url)
    shared = pod_links(redis.url)
    roster = HeldRosterReads(shared.stream_leases)
    process_ended: list[bool] = []
    app = create_app(
        settings,
        issuer_calls=discovery_calls(),
        page_build=FIXTURE_DIRECTORY,
        tables=tables,
        rule_sets=in_memory_rule_sets(),
        web_push=UnusedWebPushSubscriptions(),
        stores=stores,
        heartbeat_seconds=HEARTBEAT_SECONDS,
        pods=replace(shared, stream_leases=roster, end_process=lambda: process_ended.append(True)),
    )
    config = installed_web_auth_config(app)
    owner = signed_in_member(stores, config)
    guest = signed_in_member(stores, config)
    table = tables.create(Actor(owner.account.id, "Owner"), CreateTable(command_id="open-the-table"))
    base_url = f"http://{LOOPBACK}:{settings.port}"
    server, thread = started_server(app, settings)
    try:
        with httpx2.stream(
            "GET",
            f"{base_url}{TABLES_PATH}/{table.id}{TABLE_EVENTS_SUFFIX}",
            headers={"cookie": owner.session.cookie_header},
            timeout=STARTED_WITHIN_SECONDS,
        ) as stream:
            events = unnamed_event_data(stream.iter_lines())
            before = json.loads(next(events))

            sit_down = partial(
                tables.sit, Actor(guest.account.id, "Guest"), SitDown("take-a-seat", table.id, 2), streaming()
            )
            after = events_after_redis_is_cut(events, roster, redis, sit_down)

            refused = httpx2.get(f"{base_url}{ACCOUNT_PATH}", timeout=STARTED_WITHIN_SECONDS)
            healthy = httpx2.get(f"{base_url}{HEALTH_PATH}", timeout=STARTED_WITHIN_SECONDS)
    finally:
        roster.release()
        server.should_exit = True
        thread.join(timeout=STARTED_WITHIN_SECONDS)

    assert before["version"] > 0
    assert after == []
    assert process_ended == []
    assert refused.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert healthy.status_code == HTTPStatus.OK
