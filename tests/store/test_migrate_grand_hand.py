import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.engine.schieberamsch import GrandHandRule
from skat.store.migrate import migrate
from skat.store.tables import metadata
from tests.support.migrations import run_in_transaction, upgrade_to
from tests.support.rule_set_rows import sets_of

pytestmark = pytest.mark.integration

RAMSCH_OPTIONS = (
    "ramsch_occasion = 'passed-in', ramsch_scoring = 'points', ramsch_jungfrau = 'off', ramsch_durchmarsch = 'off'"
)


class TestFromATableWithPushingAtRevisionThirtyTwo:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0032 holding a table and a rule set that play a Ramsch with pushing, then taken to head."""
        upgrade_to(unmigrated_engine, "0032")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('t', 3)"))
            connection.execute(text(f"UPDATE tables SET {RAMSCH_OPTIONS}, ramsch_pushing = 'jacks-stay'"))  # noqa: S608 - a fixed literal
            connection.execute(text("INSERT INTO rule_sets (id, owner_account, name) VALUES ('1', 'a', 'x')"))
            connection.execute(text(f"UPDATE rule_sets SET {RAMSCH_OPTIONS}, ramsch_pushing = 'jacks-stay'"))  # noqa: S608 - a fixed literal
        migrate(unmigrated_engine)
        return unmigrated_engine

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    def test_every_old_table_and_set_reads_no_grand_hand_choice(self, migrated, table):
        select = text(f"SELECT ramsch_grand_hand FROM {table}")  # noqa: S608 - only the test's fixed literals reach this text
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
        run_in_transaction(migrated, text(f"UPDATE series SET ramsch_grand_hand = '{value}'"))  # noqa: S608 - a fixed literal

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
