import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.engine.schieberamsch import GrandHandRule
from skat.store.tables import metadata
from tests.support.migrations import migrated_from, run_in_transaction, select_of
from tests.support.rule_set_rows import sets_of

pytestmark = pytest.mark.integration


class TestFromATableWithPushingAtRevisionThirtyTwo:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0032 holding a table and a rule set that play a Ramsch with pushing, then taken to head."""
        return migrated_from(
            unmigrated_engine,
            "0032",
            text("INSERT INTO tables (id, version) VALUES ('t', 3)"),
            text(
                "UPDATE tables SET ramsch_occasion = 'passed-in', ramsch_scoring = 'points',"
                " ramsch_jungfrau = 'off', ramsch_durchmarsch = 'off', ramsch_pushing = 'jacks-stay'"
            ),
            text("INSERT INTO rule_sets (id, owner_account, name) VALUES ('1', 'a', 'x')"),
            text(
                "UPDATE rule_sets SET ramsch_occasion = 'passed-in', ramsch_scoring = 'points',"
                " ramsch_jungfrau = 'off', ramsch_durchmarsch = 'off', ramsch_pushing = 'jacks-stay'"
            ),
        )

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    def test_every_old_table_and_set_reads_no_grand_hand_choice(self, migrated, table):
        select = select_of(table, "ramsch_grand_hand")
        with migrated.connect() as connection:
            assert connection.execute(select).scalar_one() is None

    def test_an_old_set_reads_the_grand_hand_off(self, migrated):
        (rule_set,) = sets_of(migrated, "a")

        assert rule_set.options.ramsch.grand_hand is GrandHandRule.OFF

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []

    @pytest.mark.parametrize("value", ["allowed", "off"])
    def test_accepts_a_grand_hand_choice_on_a_table_with_pushing(self, migrated, value):
        run_in_transaction(migrated, text("UPDATE series SET ramsch_grand_hand = :value").bindparams(value=value))

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("UPDATE series SET ramsch_grand_hand = 'always'", id="a-choice-outside-the-two"),
            pytest.param(
                "UPDATE rule_sets SET ramsch_pushing = NULL, ramsch_grand_hand = 'allowed'",
                id="a-set-with-a-choice-and-no-pushing",
            ),
        ],
    )
    def test_refuses_a_grand_hand_choice_that_is_none(self, migrated, statement):
        refused = text(statement)

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)
