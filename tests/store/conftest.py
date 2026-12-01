import random
import secrets

import pytest

from skat.store.migrate import create_store_engine
from skat.store.tables import PostgresTableTransactions
from skat.table.service import TableService
from tests.support.seated_tables import seated_table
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
def stored():
    """The reader of a table as a transactions port holds it; a restart test hands it the port it restarted."""
    return read


@pytest.fixture
def table_id(service):
    """The id of a table its opener opened and nobody else sat at."""
    return seated_table(service, seats=1).value
