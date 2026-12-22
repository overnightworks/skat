from functools import partial
from typing import TYPE_CHECKING

import pytest

from skat.store.migrate import create_store_engine
from tests.support.database_relay import DatabaseRelay
from tests.support.postgres import created_database, migrated_template
from tests.support.redis import fresh_database_url
from tests.support.seated_tables import seated_table
from tests.support.sign_in_settings import SignInSettings, build_sign_in_settings

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from sqlalchemy import Engine


@pytest.fixture
def sign_in_settings(tmp_path: Path) -> Callable[..., SignInSettings]:
    return partial(build_sign_in_settings, tmp_path)


@pytest.fixture(scope="session")
def postgres_template() -> Iterator[str]:
    """The name of the migrated template database; the first test that asks creates it."""
    with migrated_template() as name:
        yield name


@pytest.fixture
def database_url(postgres_template: str) -> Iterator[str]:
    """A migrated database of this test's own."""
    with created_database(postgres_template) as url:
        yield url


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    """A store engine on the test's migrated database."""
    engine = create_store_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def redis_url() -> str:
    """The URL of this worker's Redis database, emptied for this test."""
    return fresh_database_url()


@pytest.fixture
def unmigrated_database_url() -> Iterator[str]:
    with created_database() as url:
        yield url


@pytest.fixture
def relay_in_front_of() -> Iterator[Callable[[str], DatabaseRelay]]:
    """Puts a relay in front of a database; its `url` reaches the database through the relay."""
    relays: list[DatabaseRelay] = []

    def relay(database_url: str) -> DatabaseRelay:
        relays.append(DatabaseRelay(database_url))
        return relays[-1]

    yield relay
    for each in relays:
        each.close()


@pytest.fixture
def table_id(service):
    """The id of a table its opener opened and nobody else sat at, on the module's `service`."""
    return seated_table(service, seats=1).value
