import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.store.tables import metadata
from tests.support.migrations import list_row, migrated_from, ramsch_list_row, run_in_transaction, select_of

pytestmark = pytest.mark.integration


class TestFromARamschTableAndItsListAtRevisionTwentySix:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0026 holding a table that plays Ramsch, its list and a saved set, then taken to head."""
        return migrated_from(
            unmigrated_engine,
            "0026",
            text("INSERT INTO tables (id, version) VALUES ('t', 3)"),
            text(
                "UPDATE tables SET ramsch_occasion = 'passed-in', ramsch_scoring = 'points',"
                " ramsch_jungfrau = 'off', ramsch_durchmarsch = 'off'"
            ),
            list_row(),
            ramsch_list_row(ordinal=2),
            text("INSERT INTO rule_sets (id, owner_account, name) VALUES ('1', 'a', 'x')"),
        )

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    def test_every_old_table_and_set_reads_no_pushing_rule(self, migrated, table):
        select = select_of(table, "ramsch_pushing")
        with migrated.connect() as connection:
            assert connection.execute(select).scalar_one() is None

    def test_every_old_list_row_reads_no_push(self, migrated):
        with migrated.connect() as connection:
            pushes = connection.execute(text("SELECT pushes FROM game_list ORDER BY ordinal")).scalars().all()

        assert pushes == [0, 0]

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []

    def test_accepts_a_pushing_rule_on_a_table_that_plays_ramsch_and_a_ramsch_row_with_its_pushes(self, migrated):
        run_in_transaction(migrated, text("UPDATE series SET ramsch_pushing = 'jacks-may-go'"))
        run_in_transaction(migrated, text("UPDATE game_list SET pushes = 3 WHERE kind = 'ramsch'"))

        with migrated.connect() as connection:
            row = connection.execute(
                text("SELECT t.ramsch_pushing, g.pushes FROM series t, game_list g WHERE g.kind = 'ramsch'")
            ).one()

        assert tuple(row) == ("jacks-may-go", 3)

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("UPDATE series SET ramsch_pushing = 'always'", id="a-rule-outside-the-three"),
            pytest.param("UPDATE rule_sets SET ramsch_pushing = 'jacks-stay'", id="a-set-with-pushing-and-no-ramsch"),
            pytest.param("UPDATE game_list SET pushes = 4 WHERE kind = 'ramsch'", id="four-pushes"),
            pytest.param("UPDATE game_list SET pushes = -1 WHERE kind = 'ramsch'", id="negative-pushes"),
            pytest.param("UPDATE game_list SET pushes = 1 WHERE kind = 'declared'", id="a-declared-game-with-a-push"),
        ],
    )
    def test_refuses_a_pushing_fact_that_is_none(self, migrated, statement):
        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, text(statement))
