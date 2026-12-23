import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.store.schema import options_of
from skat.store.tables import metadata
from tests.support.migrations import migrated_from, only_row, run_in_transaction
from tests.support.rule_set_rows import sets_of
from tests.support.series_store import series_rows

pytestmark = pytest.mark.integration

COUNT_OF_HANDS = text("SELECT count(*) FROM passed_in_hands")


def passed_in_row(**changed):
    columns = {
        "table_id": "'t'",
        "series_number": 1,
        "ordinal": 1,
        "after_game": 0,
        "seat_1_account": "'account-anna'",
        "seat_2_account": "'account-ben'",
        "seat_3_account": "'account-cleo'",
        "seat_1_kind": "'person'",
        "seat_2_kind": "'person'",
        "seat_3_kind": "'agent'",
        **changed,
    }
    names, values = ", ".join(columns), ", ".join(str(value) for value in columns.values())
    return text(f"INSERT INTO passed_in_hands ({names}) VALUES ({values})")  # noqa: S608 - only the test's fixed literals reach this text


class TestFromATableAndASetAtRevisionSeventySeven:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0077 holding a table with its first series and a rule set, then taken to head."""
        return migrated_from(
            unmigrated_engine,
            "0077",
            text("INSERT INTO tables (id, version) VALUES ('t', 1)"),
            text("INSERT INTO series (table_id, number) VALUES ('t', 1)"),
            text("INSERT INTO rule_sets (id, owner_account, name) VALUES ('1', 'a', 'x')"),
        )

    def test_an_old_series_and_an_old_set_play_the_variant_off(self, migrated):
        (old_series,) = series_rows(migrated, "t")
        (old_set,) = sets_of(migrated, "a")

        assert (options_of(old_series).baguette, old_set.options.baguette) == (None, None)

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []

    def test_the_passed_in_hands_of_a_series_go_with_it_as_the_release_before_deletes_it(self, migrated):
        run_in_transaction(migrated, passed_in_row())

        run_in_transaction(migrated, text("DELETE FROM series WHERE table_id = 't'"))

        assert only_row(migrated, COUNT_OF_HANDS) == (0,)

    @pytest.mark.parametrize(
        ("changed", "refused_by"),
        [
            ({"ordinal": 0}, "passed_in_hands_ordinal_counts_from_one"),
            ({"after_game": -1}, "passed_in_hands_after_game_is_not_negative"),
            ({"seat_1_kind": "'robot'"}, "passed_in_hands_seat_1_kind_is_a_kind"),
            ({"seat_2_kind": "'robot'"}, "passed_in_hands_seat_2_kind_is_a_kind"),
            ({"seat_3_kind": "'robot'"}, "passed_in_hands_seat_3_kind_is_a_kind"),
        ],
        ids=["ordinal", "after-game", "kind-of-seat-1", "kind-of-seat-2", "kind-of-seat-3"],
    )
    def test_a_row_that_is_no_passed_in_hand_is_refused(self, migrated, changed, refused_by):
        with pytest.raises(IntegrityError, match=refused_by):
            run_in_transaction(migrated, passed_in_row(**changed))
