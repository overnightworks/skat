"""An agent's lease lives in Redis, so its lapse fires on exactly one of two pods: the pod that takes it stores the
chair hold and the empty table's wait, the chair is freed once the hold is up, and the other pod does nothing.
"""

import asyncio
import time
from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from agents.mcp_server.redis_place_store import CLAIM_FOR, RedisPlaceStore
from agents.member import LEASE_SECONDS, MemberFacts
from agents.turn import Principal
from logline import Outcome
from redis.asyncio import Redis as AsyncRedis
from tandem import Leases

from skat.store.redis_clients import WAKE_KEY_PREFIX
from skat.web.presence import HOLD_SWEEP_EVERY_SECONDS
from skat.web.presence_line import EVENT, PresenceTimer
from tests.support.pods import Pods, running_pods
from tests.support.redis import AGENT_KEY_PREFIX
from tests.support.sign_in_settings import TEST_ISSUER

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = [pytest.mark.postgres, pytest.mark.redis]

HOLD_SECONDS = 4
EMPTY_TABLE_SECONDS = 600
POLL_SECONDS = 0.2
# What a loaded runner may add to the lapse's handover, the hold and the sweep.
MARGIN_SECONDS = 30
OUTCOME_WITHIN_SECONDS = HOLD_SECONDS + HOLD_SWEEP_EVERY_SECONDS + MARGIN_SECONDS
AGENT_SEAT = 1
# The line agents writes for each signal the place store publishes to an agent.
PLACE_PUBLISHED = "place_publish.ended"


@pytest.fixture
def pods(postgres_template, tmp_path) -> Iterator[Pods]:
    with running_pods(
        postgres_template, tmp_path, chair_hold_seconds=HOLD_SECONDS, empty_table_seconds=EMPTY_TABLE_SECONDS
    ) as running:
        running.settle_leases()
        yield running


async def _renewed_then_ended(redis_url: str, account_id: str) -> None:
    """Renew the account's lease through the place store, as the pod that heard the agent's call does, and end that
    generation at once through tandem's leases over agents' `member` family, the holder taken from its roster.
    """
    client = AsyncRedis.from_url(redis_url)  # pyright: ignore[reportUnknownMemberType]
    try:
        renewal = await RedisPlaceStore(client, key_prefix=WAKE_KEY_PREFIX).renew(
            Principal(iss=TEST_ISSUER, sub=account_id), MemberFacts(owner="owner-felix", name="Nova")
        )
        leases = Leases(
            client,
            key_prefix=AGENT_KEY_PREFIX,
            family="member",
            lasts=timedelta(seconds=LEASE_SECONDS),
            claim_for=CLAIM_FOR,
        )
        (holder,) = (await leases.live()).holders
        assert await leases.end(holder, renewal.generation)
    finally:
        await client.aclose()


def lapse_lines(pods: Pods) -> list[int]:
    """How many lapses of agents' leases each pod handled without failing, the first pod's count first."""
    return [
        sum(
            line["timer"] == PresenceTimer.LEASE_LAPSE and line["outcome"] == Outcome.OK
            for line in process.log_lines(EVENT)
        )
        for process in (pods.first, pods.second)
    ]


def place_publications(pods: Pods) -> list[int]:
    """How many signals to the agent each pod published, the first pod's count first."""
    return [len(process.log_lines(PLACE_PUBLISHED)) for process in (pods.first, pods.second)]


def held_accounts(pods: Pods, table_id: str) -> set[str]:
    return {account_id for account_id, _due_at in pods.stored_holds(table_id)}


def wait_until(condition, what: str, within: float = OUTCOME_WITHIN_SECONDS) -> None:
    since = time.monotonic()
    while not condition():
        assert time.monotonic() - since < within, f"{what} did not come in time"
        time.sleep(POLL_SECONDS)


def test_a_lapse_of_an_agents_lease_stores_the_hold_and_the_wait_and_frees_the_chair_on_exactly_one_pod(pods):
    cookie, _person = pods.member()
    table_id = pods.table_opened_by(pods.first, cookie)
    account_id = pods.seat_agent(table_id, AGENT_SEAT)
    pods.set_empty_since(table_id, None)

    asyncio.run(_renewed_then_ended(pods.redis_url, account_id))

    wait_until(lambda: held_accounts(pods, table_id) == {account_id}, "the chair hold")
    wait_until(lambda: pods.table_row(table_id).empty_since is not None, "the empty table's wait")
    wait_until(
        lambda: pods.table_at(pods.first, table_id, cookie)["chairs"][AGENT_SEAT - 1]["occupant_name"] is None,
        "the freed chair",
    )
    time.sleep(CLAIM_FOR.total_seconds())
    assert sorted(lapse_lines(pods)) == [0, 1]
    assert held_accounts(pods, table_id) == set()


def test_the_freeing_of_the_lapsed_agents_chair_tells_the_agent_from_exactly_one_pod(pods):
    cookie, _person = pods.member()
    table_id = pods.table_opened_by(pods.first, cookie)
    account_id = pods.seat_agent(table_id, AGENT_SEAT)
    pods.set_empty_since(table_id, None)
    assert place_publications(pods) == [0, 0]

    asyncio.run(_renewed_then_ended(pods.redis_url, account_id))

    wait_until(lambda: sum(place_publications(pods)) > 0, "the agent's signal")
    time.sleep(CLAIM_FOR.total_seconds())
    assert pods.table_at(pods.first, table_id, cookie)["chairs"][AGENT_SEAT - 1]["occupant_name"] is None
    assert sorted(place_publications(pods))[0] == 0
