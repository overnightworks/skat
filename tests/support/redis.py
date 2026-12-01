import os
from urllib.parse import urlsplit

import pytest
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from tandem.testing import settle_epoch

from skat.store.redis_clients import WAKE_KEY_PREFIX

URL_ENVIRONMENT_VARIABLE = "SKAT_TEST_REDIS_URL"
# agents keeps its keys under the app's key prefix and this suffix.
AGENT_KEY_PREFIX = f"{WAKE_KEY_PREFIX}-agents"
UNDISTRIBUTED_WORKER = "master"
WORKER_PREFIX = "gw"


def server_url() -> str:
    """The throwaway server's URL; `scripts/test_stores.sh` and CI's service provide it."""
    url = os.environ.get(URL_ENVIRONMENT_VARIABLE)
    if not url:
        pytest.fail(f"{URL_ENVIRONMENT_VARIABLE} names no Redis; run the tests through scripts/test_stores.sh")
    return url


def _worker_index() -> int:
    worker = os.environ.get("PYTEST_XDIST_WORKER", UNDISTRIBUTED_WORKER)
    return 0 if worker == UNDISTRIBUTED_WORKER else int(worker.removeprefix(WORKER_PREFIX))


def fresh_database_url() -> str:
    """The URL of this xdist worker's own Redis database, emptied, so that keys never cross tests or workers."""
    index = _worker_index()
    url = urlsplit(server_url())._replace(path=f"/{index}").geturl()
    with Redis.from_url(url) as redis:
        databases = int(redis.config_get("databases")["databases"])
        if index >= databases:
            pytest.fail(f"worker {index} has no Redis database of its own among {databases}; run fewer workers")
        redis.flushdb()
    return url


def end_subscriptions(url: str) -> None:
    """Ends the pub/sub connections of the database `url` names, as a restart of the server would, and no other
    database's: the server is shared with the other workers' tests.
    """
    database = int(urlsplit(url).path.removeprefix("/"))
    with Redis.from_url(url) as redis:
        for client in redis.client_list(_type="pubsub"):
            if int(client["db"]) == database:
                redis.client_kill_filter(_id=client["id"])


async def _settle_epochs(url: str, *key_prefixes: str) -> None:
    client = AsyncRedis.from_url(url)  # pyright: ignore[reportUnknownMemberType]
    try:
        for key_prefix in key_prefixes:
            await settle_epoch(client, key_prefix=key_prefix)
    finally:
        await client.aclose()


async def settle_agent_epoch(url: str) -> None:
    """Ends the restart grace of the agents' leases on the Redis at `url`: the roster then vouches that no agent is
    present where it lists none.
    """
    await _settle_epochs(url, AGENT_KEY_PREFIX)


async def settle_lease_epochs(url: str) -> None:
    """Ends the restart grace of every lease the pods keep on the Redis at `url`: the streams' and the agents'."""
    await _settle_epochs(url, WAKE_KEY_PREFIX, AGENT_KEY_PREFIX)
