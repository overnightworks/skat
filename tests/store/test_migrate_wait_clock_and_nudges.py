import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from skat.store.tables import metadata
from tests.support.migrations import migrated_from, only_row

pytestmark = pytest.mark.integration


class TestFromATableAtRevisionSixtyEight:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0068 holding a table with a chair, then taken to head."""
        return migrated_from(
            unmigrated_engine,
            "0068",
            text("INSERT INTO tables (id, version, dealer, last_played_at) VALUES ('t', 1, 2, now())"),
            text("INSERT INTO chairs (table_id, seat) VALUES ('t', 1)"),
        )

    def test_a_table_that_exists_waits_from_the_migrations_time(self, migrated):
        select = text("SELECT waiting_since <= now() AND waiting_since > now() - interval '1 hour' FROM tables")

        assert only_row(migrated, select) == (True,)

    def test_a_chair_that_exists_has_no_nudges(self, migrated):
        select = text("SELECT nudge_version, nudge_seats, nudged_at FROM chairs")

        assert only_row(migrated, select) == (None, None, None)

    def test_a_table_the_release_before_inserts_carries_a_start_by_default(self, migrated):
        with migrated.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('later', 1)"))

        select = text("SELECT waiting_since IS NOT NULL FROM tables WHERE id = 'later'")
        assert only_row(migrated, select) == (True,)

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []
