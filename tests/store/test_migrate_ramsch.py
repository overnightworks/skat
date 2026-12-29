import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.store.migrate import migrate
from skat.store.tables import metadata
from tests.support.migrations import list_row, ramsch_list_row, run_in_transaction, select_of, update_of, upgrade_to

pytestmark = pytest.mark.integration

RAMSCH_OPTIONS = {
    "ramsch_occasion": "passed-in",
    "ramsch_scoring": "points",
    "ramsch_jungfrau": "off",
    "ramsch_durchmarsch": "off",
}


class TestFromALiveTableAndAGameAtRevisionTwenty:
    @pytest.fixture
    def at_revision(self, unmigrated_engine):
        """A database at 0020 holding a table in play, a game list row and a saved rule set, then taken to its
        successor 0021, where the list's checks of that revision stand.
        """
        upgrade_to(unmigrated_engine, "0020")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 3, 2)"))
            connection.execute(list_row())
            connection.execute(text("INSERT INTO rule_sets (id, owner_account, name) VALUES ('1', 'a', 'x')"))
        upgrade_to(unmigrated_engine, "0021")
        return unmigrated_engine

    # each class migrates its own revision, so its check cannot share one fixture
    @pytest.fixture
    def migrated(self, at_revision):
        migrate(at_revision)
        return at_revision

    def test_the_old_row_reads_declared_with_its_values_and_no_ramsch_column(self, migrated):
        with migrated.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT kind, declarer_seat, game, score, seat_1_points, durchmarsch_seat, jungfrau FROM game_list"
                )
            ).one()

        assert tuple(row) == ("declared", 1, "kreuz", 48, None, None, None)

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    def test_the_old_table_and_rule_set_play_without_ramsch(self, migrated, table):
        select = select_of(table, *RAMSCH_OPTIONS)
        with migrated.connect() as connection:
            options = connection.execute(select).one()

        assert tuple(options) == (None, None, None, None)

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []

    def test_accepts_a_ramsch_row_with_its_seats_and_a_score_beyond_a_smallint(self, at_revision):
        run_in_transaction(at_revision, ramsch_list_row(ordinal=2, seat_1_score=-61440, durchmarsch_seat=2))

        with at_revision.connect() as connection:
            row = connection.execute(
                text("SELECT kind, game, seat_1_score, durchmarsch_seat FROM game_list WHERE ordinal = 2")
            ).one()

        assert tuple(row) == ("ramsch", None, -61440, 2)

    @pytest.mark.parametrize(
        "changed",
        [
            pytest.param({"game": "kreuz"}, id="a-ramsch-with-a-game"),
            pytest.param({"declarer_seat": 1}, id="a-ramsch-with-a-declarer"),
            pytest.param({"bid": 18}, id="a-ramsch-with-a-bid"),
            pytest.param({"kontra_word": "kontra"}, id="a-ramsch-with-a-word"),
            pytest.param({"matadors_mit": True, "matadors_count": 2}, id="a-ramsch-with-matadors"),
            pytest.param({"seat_3_score": None}, id="a-ramsch-without-a-score"),
            pytest.param({"seat_2_points": None}, id="a-ramsch-without-points"),
            pytest.param({"jungfrau": None}, id="a-ramsch-without-the-jungfrau-fact"),
            pytest.param({"seat_1_points": 121}, id="points-beyond-the-card-points"),
            pytest.param({"seat_1_points": -1}, id="negative-points"),
            pytest.param({"durchmarsch_seat": 4}, id="a-durchmarsch-by-no-seat"),
            pytest.param({"kind": "push"}, id="an-unknown-kind"),
        ],
    )
    def test_refuses_a_ramsch_row_that_is_no_ramsch(self, at_revision, changed):
        refused = ramsch_list_row(ordinal=2, **changed)

        with pytest.raises(IntegrityError):
            run_in_transaction(at_revision, refused)

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param({"seat_1_points": 40}, id="a-declared-row-with-points"),
            pytest.param({"seat_2_score": 0}, id="a-declared-row-with-a-score"),
            pytest.param({"durchmarsch_seat": 1}, id="a-declared-row-with-a-durchmarsch"),
            pytest.param({"jungfrau": False}, id="a-declared-row-with-the-jungfrau-fact"),
            pytest.param({"game": None}, id="a-declared-row-without-a-game"),
            pytest.param({"matadors_mit": None, "matadors_count": None}, id="a-suit-game-without-matadors"),
            pytest.param({"kind": "ramsch"}, id="a-declared-row-called-a-ramsch"),
        ],
    )
    def test_refuses_a_declared_row_that_is_no_declared_game(self, migrated, change):
        refused = update_of("game_list", change)

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    @pytest.mark.parametrize(
        "change",
        [
            pytest.param({"ramsch_occasion": "passed-in"}, id="an-occasion-alone"),
            pytest.param(
                {"ramsch_occasion": "passed-in", "ramsch_scoring": "points", "ramsch_jungfrau": "off"},
                id="three-of-four",
            ),
            pytest.param({**RAMSCH_OPTIONS, "ramsch_occasion": "ramsch-rounds"}, id="unknown-occasion"),
            pytest.param({**RAMSCH_OPTIONS, "ramsch_scoring": "tens"}, id="unknown-scoring"),
            pytest.param({**RAMSCH_OPTIONS, "ramsch_jungfrau": "twice"}, id="unknown-jungfrau"),
            pytest.param({**RAMSCH_OPTIONS, "ramsch_durchmarsch": "wins-240"}, id="unknown-durchmarsch"),
        ],
    )
    def test_the_checks_refuse_what_is_no_ramsch_option_on_a_table_or_a_rule_set(self, migrated, table, change):
        refused = update_of(table, change)

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)

    @pytest.mark.parametrize("table", ["series", "rule_sets"])
    def test_accepts_the_four_ramsch_options_together(self, migrated, table):
        options = {**RAMSCH_OPTIONS, "ramsch_scoring": "skat-to-loser", "ramsch_durchmarsch": "wins-120-flat"}
        run_in_transaction(migrated, update_of(table, options))

        with migrated.connect() as connection:
            stored = connection.execute(select_of(table, "ramsch_scoring")).scalar_one()

        assert stored == "skat-to-loser"
