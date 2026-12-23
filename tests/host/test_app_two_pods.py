"""Two servers of one Skat on one Redis, as two pods: an agent that listens on one is listed on the page of the other,
and the key the page of one gave calls the agent through the other.
"""

import asyncio
import json
import logging
import time
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
from typing import TYPE_CHECKING

import httpx2
import pytest
import structlog
from webauth.config import installed_web_auth_config

from skat.host.app import create_app
from skat.table.reacting import REACTIONS_PER_WINDOW, Reaction
from skat.web.calling import TABLE_AGENT_CALL_SUFFIX, TABLE_AGENTS_SUFFIX
from skat.web.constants import GRACEFUL_SHUTDOWN_SECONDS
from skat.web.reacting import TABLE_REACTION_SUFFIX
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.e2e.support.listening_agent import ListeningAgent
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import in_memory_tables
from tests.support.in_memory_stores import UnusedWebPushSubscriptions, in_memory_stores
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.redis import pod_links, settle_lease_epochs
from tests.support.running_server import STARTED_WITHIN_SECONDS, started_server, uvicorn_errors
from tests.support.sign_in_settings import A_CALLERS_GROUP, TEST_PUBLIC_ORIGIN
from tests.support.signed_in import new_account, signed_in_member
from tests.support.skat_issuer import SkatIssuer
from tests.support.skat_process import LOOPBACK, free_port, unnamed_event_data

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.redis

NOVA = "agent-nova"


def settled_leases(redis_url):
    asyncio.run(settle_lease_epochs(redis_url))


@pytest.fixture
def pods(sign_in_settings, redis_url):
    """Two servers of one app over one set of accounts and tables and one Redis; each a `SimpleNamespace` of the
    address, the issuer that signs the agents' tokens, which both trust, and the running server with its thread.
    """
    settled_leases(redis_url)
    settings = sign_in_settings(host=LOOPBACK, port=free_port(), redis_url=redis_url)
    issuer = SkatIssuer(settings)
    stores, tables = in_memory_stores(), in_memory_tables()
    with ExitStack() as running:
        servers = []
        for port in (settings.settings.port, free_port()):
            pod_settings = settings.settings.model_copy(update={"port": port})
            app = create_app(
                pod_settings,
                page_build=FIXTURE_DIRECTORY,
                tables=tables,
                rule_sets=in_memory_rule_sets(),
                web_push=UnusedWebPushSubscriptions(),
                stores=stores,
                issuer_calls=issuer.calls,
                pods=pod_links(redis_url),
            )
            server, thread = started_server(app, pod_settings)
            running.callback(thread.join, STARTED_WITHIN_SECONDS)
            running.callback(setattr, server, "should_exit", True)
            servers.append(
                SimpleNamespace(
                    redis_url=redis_url,
                    base_url=f"http://{LOOPBACK}:{port}",
                    issuer=issuer,
                    stores=stores,
                    config=installed_web_auth_config(app),
                    server=server,
                    thread=thread,
                )
            )
        yield servers


def felix_of(pod, issuer):
    account = new_account(pod.stores)
    token = issuer.refresh_token_for(account.id)
    member = signed_in_member(pod.stores, pod.config, account=account, refresh_token=token)
    return SimpleNamespace(id=account.id, cookie=member.session.cookie_header)


def agents_at(pod, felix, table_id):
    return httpx2.get(
        f"{pod.base_url}{TABLES_PATH}/{table_id}{TABLE_AGENTS_SUFFIX}",
        headers={"cookie": felix.cookie, "accept": "application/json"},
        timeout=STARTED_WITHIN_SECONDS,
    ).json()


@contextmanager
def felix_watching(pod, felix, table_id) -> Iterator[None]:
    """Felix has an open stream on his table at `pod`."""
    with httpx2.stream(
        "GET",
        f"{pod.base_url}{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}",
        headers={"cookie": felix.cookie},
        timeout=STARTED_WITHIN_SECONDS,
    ) as stream:
        events = unnamed_event_data(stream.iter_lines())
        next(events)
        yield


@pytest.fixture
def felix_at_a_table(pods):
    """Felix, who owns the agents, and the id of the table he opened on the first pod."""
    felix = felix_of(pods[0], pods[0].issuer)
    opened = httpx2.post(
        f"{pods[0].base_url}{TABLES_PATH}",
        json={"command_id": "command-open", "series_length": 3},
        headers={"cookie": felix.cookie, "origin": TEST_PUBLIC_ORIGIN, "accept": "application/json"},
        timeout=STARTED_WITHIN_SECONDS,
    )
    return felix, opened.json()["id"]


@pytest.mark.parametrize(("listens_on", "page_on"), [(0, 1), (1, 0)], ids=["listens-on-a", "listens-on-b"])
def test_an_agent_listening_on_one_server_is_listed_and_called_through_the_other_with_the_key_it_gave(
    pods, felix_at_a_table, listens_on, page_on
):
    felix, table_id = felix_at_a_table
    agent = ListeningAgent(pods[listens_on], felix.id, "Nova", NOVA)
    try:
        with felix_watching(pods[listens_on], felix, table_id):
            gave = agents_at(pods[listens_on], felix, table_id)
            seen = agents_at(pods[page_on], felix, table_id)
            (row,) = seen["rows"]
            called = httpx2.post(
                f"{pods[page_on].base_url}{TABLES_PATH}/{table_id}{TABLE_AGENTS_SUFFIX}/{row['key']}{TABLE_AGENT_CALL_SUFFIX}",
                headers={"cookie": felix.cookie, "origin": TEST_PUBLIC_ORIGIN, "accept": "application/json"},
                timeout=STARTED_WITHIN_SECONDS,
            )
    finally:
        agent.close()

    assert [(each["name"], each["key"]) for each in gave["rows"]] == [("Nova", row["key"])]
    assert (row["name"], row["state"], called.status_code) == ("Nova", "available", 200)
    assert called.json()["rows"][0]["state"] == "inviting"


def test_a_stop_of_the_pod_an_agent_listens_on_completes_its_listen_and_it_listens_on_the_other(
    pods, felix_at_a_table, caplog
):
    felix, table_id = felix_at_a_table
    stopping, staying = pods
    agent = ListeningAgent(stopping, felix.id, "Nova", NOVA)
    with uvicorn_errors() as errors, structlog.testing.capture_logs() as lines:
        try:
            agent.leave_at_the_next_completion()
            began = time.monotonic()
            stopping.server.should_exit = True
            stopping.thread.join(STARTED_WITHIN_SECONDS)
            stopped_after = time.monotonic() - began
            completed = agent.listen_completed_within(STARTED_WITHIN_SECONDS)
            with felix_watching(staying, felix, table_id):
                between = agents_at(staying, felix, table_id)["rows"]
                again = ListeningAgent(staying, felix.id, "Nova", NOVA)
                again.close()
        finally:
            agent.close()

    assert stopped_after < GRACEFUL_SHUTDOWN_SECONDS
    logged = errors + [record for record in caplog.get_records("call") if record.levelno >= logging.ERROR]
    # Skat's structlog lines reach no stdlib logger in this process.
    assert [record.getMessage() for record in logged] + [line for line in lines if line["log_level"] == "error"] == []
    assert completed
    assert [(row["name"], row["state"]) for row in between] == [("Nova", "available")]


def test_a_reaction_thrown_on_one_pod_reaches_a_stream_on_the_other(pods, felix_at_a_table):
    felix, table_id = felix_at_a_table
    reaction_headers = {"cookie": felix.cookie, "origin": TEST_PUBLIC_ORIGIN, "accept": "application/json"}

    with httpx2.stream(
        "GET",
        f"{pods[1].base_url}{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}",
        headers={"cookie": felix.cookie},
        timeout=STARTED_WITHIN_SECONDS,
    ) as stream:
        events = unnamed_event_data(stream.iter_lines())
        first_view = json.loads(next(events))

        thrown = httpx2.post(
            f"{pods[0].base_url}{TABLES_PATH}/{table_id}{TABLE_REACTION_SUFFIX}",
            json={"reaction": str(Reaction.FIRE)},
            headers=reaction_headers,
            timeout=STARTED_WITHIN_SECONDS,
        )
        received = next(
            reaction for raw in events for reaction in json.loads(raw)["reactions"] if reaction["number"] == 1
        )

    assert thrown.status_code == 200
    assert received == {
        "number": 1,
        "reaction": "fire",
        "by_seat": 1,
        "by_name": first_view["chairs"][0]["occupant_name"],
    }


def test_the_reaction_limit_of_a_person_is_spent_across_both_pods(pods, felix_at_a_table):
    felix, table_id = felix_at_a_table
    reaction_headers = {"cookie": felix.cookie, "origin": TEST_PUBLIC_ORIGIN, "accept": "application/json"}

    answers = [
        httpx2.post(
            f"{pods[index % 2].base_url}{TABLES_PATH}/{table_id}{TABLE_REACTION_SUFFIX}",
            json={"reaction": str(Reaction.CLAP)},
            headers=reaction_headers,
            timeout=STARTED_WITHIN_SECONDS,
        )
        for index in range(REACTIONS_PER_WINDOW + 1)
    ]

    assert [answer.status_code for answer in answers] == [200] * REACTIONS_PER_WINDOW + [429]
    assert answers[-1].json()["reason"] == "too-fast"


def test_an_answer_held_on_one_pod_for_who_may_call_agents_is_the_one_the_other_pod_shows(pods, felix_at_a_table):
    felix, table_id = felix_at_a_table

    pods[0].issuer.subject_claims[felix.id]["groups"] = [A_CALLERS_GROUP]

    with felix_watching(pods[0], felix, table_id):
        shown_on_first = agents_at(pods[0], felix, table_id)["shown"]
        # The issuer now says no; only a pod that reads it again would show that.
        pods[0].issuer.subject_claims[felix.id]["groups"] = []
        shown_on_second = agents_at(pods[1], felix, table_id)["shown"]

    assert (shown_on_first, shown_on_second) == (True, True)
