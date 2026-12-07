import random
import secrets

import pytest

from skat.store.migrate import create_store_engine
from skat.store.tables import PostgresTableTransactions
from skat.table.service import TableService
from tests.support.seated_tables import WAITING_SINCE
from tests.support.series_store import read


@pytest.fixture
def engine(database_url):
    engine = create_store_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def operator_account_id():
    return f"account-{secrets.token_hex(8)}"


@pytest.fixture
def unmigrated_engine(unmigrated_database_url):
    engine = create_store_engine(unmigrated_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def transactions(engine):
    return PostgresTableTransactions(engine)


@pytest.fixture
def service(transactions):
    return TableService(transactions, random_source=random.Random(8))  # noqa: S311 - a seeded source makes the deal reproducible


@pytest.fixture
def clock():
    """The times the timed service stamps, newest last; a test appends the next time it wants stamped."""
    return [WAITING_SINCE]


@pytest.fixture
def timed_service(transactions, clock):
    """A service stamping the last time of the `clock` list."""
    return TableService(transactions, random_source=random.Random(8), now=lambda: clock[-1])  # noqa: S311 - a seeded source makes the deal reproducible


@pytest.fixture
def stored():
    """The reader of a table as a transactions port holds it; a restart test hands it the port it restarted."""
    return read
