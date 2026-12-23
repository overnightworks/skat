import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.store.migrate import create_store_engine, migrate
from tests.support.migrations import list_row, run_in_transaction, upgrade_to

pytestmark = pytest.mark.integration


class TestFromALiveTableAtRevisionThirtyNine:
    @pytest.fixture
    def migrated(self, unmigrated_database_url):
        """A database at 0039 holding a live table and a game thrown down, then taken to head."""
        engine = create_store_engine(unmigrated_database_url)
        upgrade_to(engine, "0039")
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO tables (id, version, dealer, last_played_at) VALUES ('t', 3, 2, now())")
            )
            connection.execute(text(list_row(series_number=1, ending="'thrown-down'", ended_by_seat=1)))
        migrate(engine)
        yield engine
        engine.dispose()

    def test_accepts_a_game_that_ended_shortened_by_the_declarer(self, migrated):
        run_in_transaction(migrated, text(list_row(series_number=1, ordinal=2, ending="'shortened'", ended_by_seat=1)))

    def test_refuses_a_shortened_game_no_seat_ended(self, migrated):
        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, text(list_row(series_number=1, ordinal=2, ending="'shortened'")))
