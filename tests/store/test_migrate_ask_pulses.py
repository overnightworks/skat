import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from skat.store.tables import metadata
from tests.support.migrations import migrated_from, only_row

pytestmark = pytest.mark.integration


class TestFromATableAtRevisionSixtyNine:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0069 holding a table, then taken to head."""
        return migrated_from(
            unmigrated_engine,
            "0069",
            text("INSERT INTO tables (id, version, dealer, last_played_at) VALUES ('t', 1, 2, now())"),
        )

    def test_a_table_that_exists_has_no_pulse_claim(self, migrated):
        assert only_row(migrated, text("SELECT ask_due_at FROM tables")) == (None,)

    def test_a_table_the_release_before_inserts_and_a_version_it_moves_leave_the_claim_empty(self, migrated):
        with migrated.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('later', 1)"))
            connection.execute(text("UPDATE tables SET version = 2 WHERE id = 'later'"))

        select = text("SELECT ask_due_at FROM tables WHERE id = 'later'")
        assert only_row(migrated, select) == (None,)

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []
