import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.table.look_ids import DEFAULT_TABLE_STYLE
from tests.support.migrations import migrated_from, only_row, run_in_transaction

pytestmark = pytest.mark.postgres


def set_the_first_style(engine, style):
    run_in_transaction(engine, text("UPDATE tables SET style = :style WHERE id = 'first'").bindparams(style=style))


class TestFromATableAtRevisionFortyFive:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0045 holding two tables, then taken to head."""
        return migrated_from(
            unmigrated_engine, "0045", text("INSERT INTO tables (id, version) VALUES ('first', 1), ('second', 2)")
        )

    def test_every_table_that_exists_reads_klassik(self, migrated):
        with migrated.connect() as connection:
            rows = connection.execute(text("SELECT id, style FROM tables ORDER BY id")).all()

        assert [tuple(row) for row in rows] == [("first", "klassik"), ("second", "klassik")]

    def test_accepts_the_other_style(self, migrated):
        run_in_transaction(migrated, text("UPDATE tables SET style = 'strandbar' WHERE id = 'first'"))

        assert only_row(migrated, text("SELECT style FROM tables WHERE id = 'first'")) == ("strandbar",)

    def test_the_checks_refuse_no_style(self, migrated):
        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, text("UPDATE tables SET style = NULL"))


class TestFromATableAtRevisionSeventy:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0070 holding one table in each style 0070 admits, then taken to head."""
        return migrated_from(
            unmigrated_engine,
            "0070",
            text("INSERT INTO tables (id, version, style) VALUES ('first', 1, 'klassik'), ('second', 2, 'strandbar')"),
        )

    @pytest.mark.parametrize(
        ("table_id", "style"),
        [pytest.param("first", "klassik", id="the-default-style"), pytest.param("second", "strandbar", id="the-other")],
    )
    def test_a_table_that_exists_keeps_the_style_it_had(self, migrated, table_id, style):
        row = only_row(migrated, text("SELECT style FROM tables WHERE id = :id").bindparams(id=table_id))

        assert row == (style,)

    def test_a_table_inserted_without_a_style_reads_the_default(self, migrated):
        run_in_transaction(migrated, text("INSERT INTO tables (id, version) VALUES ('third', 1)"))

        assert only_row(migrated, text("SELECT style FROM tables WHERE id = 'third'")) == (DEFAULT_TABLE_STYLE,)

    @pytest.mark.parametrize(
        "style",
        [
            pytest.param("a", id="one-letter"),
            pytest.param("pokerkeller", id="an-id-never-listed"),
            pytest.param("strand-bar", id="a-hyphenated-id"),
            pytest.param("a1", id="a-digit-after-the-first-letter"),
            pytest.param("a" * 32, id="exactly-32-characters"),
        ],
    )
    def test_a_well_formed_id_is_stored(self, migrated, style):
        set_the_first_style(migrated, style)

        assert only_row(migrated, text("SELECT style FROM tables WHERE id = 'first'")) == (style,)

    @pytest.mark.parametrize(
        "style",
        [
            pytest.param("", id="empty"),
            pytest.param(None, id="no-style"),
            pytest.param("Klassik", id="an-upper-case-letter"),
            pytest.param("1a", id="a-leading-digit"),
            pytest.param("-a", id="a-leading-hyphen"),
            pytest.param("a" * 33, id="33-characters"),
            pytest.param("a b", id="a-space"),
            pytest.param("ä", id="a-letter-beyond-ascii"),
            pytest.param("a'b", id="a-quote"),
            pytest.param("a\n", id="a-trailing-newline"),
        ],
    )
    def test_what_is_no_look_id_is_refused(self, migrated, style):
        with pytest.raises(IntegrityError):
            set_the_first_style(migrated, style)
