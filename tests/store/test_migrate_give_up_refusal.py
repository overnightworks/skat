import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.engine.declaration import Announcement
from skat.store.game_list import read_game_list
from skat.store.tables import metadata
from skat.table.records import GiveUpOptions
from tests.support.migrations import list_row, migrated_from, only_row, ramsch_list_row
from tests.support.rule_set_rows import sets_of

pytestmark = pytest.mark.postgres


class TestFromATableAndASetAtRevisionSixtySeven:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0067 holding a table with its first series, a hand's standing state, a declared and a Ramsch
        list entry and a rule set, then taken to head.
        """
        return migrated_from(
            unmigrated_engine,
            "0067",
            text("INSERT INTO tables (id, version, dealer, last_played_at) VALUES ('t', 1, 2, now())"),
            text("INSERT INTO series (table_id, number) VALUES ('t', 1)"),
            text("INSERT INTO hands (table_id, give_up_asked_by) VALUES ('t', 'forehand')"),
            text(list_row(series_number=1)),
            text(ramsch_list_row(ordinal=2, series_number=1)),
            text("INSERT INTO rule_sets (id, owner_account, name) VALUES ('1', 'a', 'x')"),
        )

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    def test_every_old_series_and_set_plays_the_switch_off(self, migrated, table):
        select = text(f"SELECT give_up_refusing_costs_schneider FROM {table}")  # noqa: S608 - only the test's fixed literals reach this text

        assert only_row(migrated, select) == (False,)

    def test_an_old_set_reads_the_official_give_up(self, migrated):
        (rule_set,) = sets_of(migrated, "a")

        assert rule_set.options.give_up == GiveUpOptions()

    def test_an_old_hand_holds_no_offer_and_no_demand(self, migrated):
        select = text("SELECT give_up_asked_by, give_up_offer, give_up_demanded FROM hands")

        assert only_row(migrated, select) == ("forehand", False, "none")

    def test_every_old_list_entry_reads_no_demand(self, migrated):
        with migrated.connect() as connection:
            declared, ramsch = read_game_list(connection, "t", 1)

        assert declared.demanded is Announcement.NONE
        assert ramsch.pushes == 0

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []

    @pytest.mark.parametrize(
        "statement",
        [
            "UPDATE hands SET give_up_demanded = 'schwarzer'",
            "UPDATE game_list SET demanded = 'schwarzer'",
        ],
        ids=["hands", "game_list"],
    )
    def test_a_demand_that_is_no_announcement_is_refused(self, migrated, statement):
        with pytest.raises(IntegrityError), migrated.begin() as connection:
            connection.execute(text(statement))
