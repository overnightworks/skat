import logging
import threading
from collections import Counter

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError

from skat.store import migrate as store_migrate
from skat.store.migrate import create_store_engine, migrate
from skat.store.tables import metadata
from tests.support.migrations import (
    FixtureRevision,
    applied_revisions,
    head_revision,
    list_row,
    only_row,
    run_in_transaction,
    served_revisions,
    upgrade_to,
    write_revisions,
)
from tests.support.table_rows import HANG_DEADLINE_SECONDS, WorkInAThread

pytestmark = pytest.mark.integration

STORE_TABLES = {
    "tables",
    "series",
    "chairs",
    "receipts",
    "hand_cards",
    "auction_plans",
    "game_list",
    "game_cards",
    "kontra_no_words",
    "hand_steps",
    "hands",
    "rule_sets",
    "member_book",
    "chair_holds",
    "next_deals",
    "accounts",
    "sessions",
    "serving_revisions",
    "web_push_subscriptions",
    "passed_in_hands",
}


def table_names(engine):
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_the_migration_files_form_one_chain_with_a_single_head():
    assert head_revision() is not None


def test_migrating_an_empty_database_creates_every_table_the_store_writes_to(unmigrated_engine):
    migrate(unmigrated_engine)

    assert table_names(unmigrated_engine) == STORE_TABLES


def test_the_migrated_schema_is_the_one_the_store_writes_to(unmigrated_engine):
    migrate(unmigrated_engine)

    with unmigrated_engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), metadata) == []


def test_the_migrated_database_holds_no_trigger_and_no_function_of_its_own(unmigrated_engine):
    migrate(unmigrated_engine)

    with unmigrated_engine.connect() as connection:
        triggers = connection.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")).scalars().all()
        functions = (
            connection.execute(
                text(
                    "SELECT proname FROM pg_proc"
                    " WHERE pronamespace NOT IN ('pg_catalog'::regnamespace, 'information_schema'::regnamespace)"
                )
            )
            .scalars()
            .all()
        )

    assert (triggers, functions) == ([], [])


def test_a_migrate_logs_each_line_of_alembics_once(unmigrated_engine, caplog):
    caplog.set_level(logging.INFO, logger="alembic")

    migrate(unmigrated_engine)

    lines = [record.getMessage() for record in caplog.records if record.name.startswith("alembic.")]
    assert lines
    assert [line for line, count in Counter(lines).items() if count > 1] == []


def test_migrating_twice_changes_nothing(unmigrated_engine):
    migrate(unmigrated_engine)
    before = applied_revisions(unmigrated_engine)

    migrate(unmigrated_engine)

    assert applied_revisions(unmigrated_engine) == before
    assert table_names(unmigrated_engine) == STORE_TABLES


@pytest.mark.parametrize(
    "statement",
    [
        pytest.param("UPDATE tables SET dealer = 4", id="dealer-above-three"),
        pytest.param("UPDATE tables SET dealer = 0", id="dealer-below-one"),
        pytest.param("INSERT INTO hand_cards VALUES ('t', 'swords', 'ace', 'skat')", id="unknown-suit"),
        pytest.param("INSERT INTO hand_cards VALUES ('t', 'hearts', 'one', 'skat')", id="unknown-rank"),
        pytest.param("INSERT INTO hand_cards VALUES ('t', 'hearts', 'ace', 'dealer')", id="unknown-holder"),
        pytest.param("INSERT INTO hand_cards VALUES ('missing', 'hearts', 'ace', 'skat')", id="unknown-table"),
    ],
)
def test_the_migrated_schema_refuses_a_dealer_or_a_card_outside_the_game(unmigrated_engine, statement):
    migrate(unmigrated_engine)
    with unmigrated_engine.begin() as connection:
        connection.execute(text("INSERT INTO tables (id, version) VALUES ('t', 1)"))

    refused = text(statement)
    with pytest.raises(IntegrityError):
        run_in_transaction(unmigrated_engine, refused)


def test_the_migrated_schema_holds_each_card_once_per_table(unmigrated_engine):
    migrate(unmigrated_engine)
    with unmigrated_engine.begin() as connection:
        connection.execute(text("INSERT INTO tables (id, version) VALUES ('t', 1)"))
        connection.execute(text("INSERT INTO hand_cards VALUES ('t', 'hearts', 'ace', 'skat')"))

    refused = text("INSERT INTO hand_cards VALUES ('t', 'hearts', 'ace', 'forehand')")
    with pytest.raises(IntegrityError):
        run_in_transaction(unmigrated_engine, refused)


def test_two_migrations_at_once_serialise_and_both_succeed(unmigrated_database_url):
    engines = [create_store_engine(unmigrated_database_url) for _ in range(2)]
    failures: list[BaseException] = []
    start = threading.Barrier(2)

    def run(engine):
        start.wait()
        try:
            migrate(engine)
        except BaseException as failure:
            failures.append(failure)

    threads = [threading.Thread(target=run, args=(engine,)) for engine in engines]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert failures == []
    assert applied_revisions(engines[0]) == {head_revision()}
    for engine in engines:
        engine.dispose()


def test_a_migration_gives_up_on_a_held_lock_and_changes_nothing(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(store_migrate, "MIGRATION_LOCK_TIMEOUT_MILLISECONDS", 200)
    write_revisions(tmp_path, FixtureRevision("alters_chairs", ("ALTER TABLE chairs ADD COLUMN extra text",)))

    def run():
        upgrade_to(engine, "alters_chairs", extra_versions=tmp_path)

    blocked = WorkInAThread(run)
    with engine.connect() as reader:
        reader.execute(text("SELECT count(*) FROM chairs"))
        blocked.start()
        with pytest.raises(OperationalError, match="lock timeout"):
            blocked.join(HANG_DEADLINE_SECONDS)

    assert applied_revisions(engine) == served_revisions(engine) == {head_revision()}
    assert "extra" not in {column["name"] for column in inspect(engine).get_columns("chairs")}

    run()

    assert applied_revisions(engine) == {"alters_chairs"}
    assert "alters_chairs" in served_revisions(engine)


class TestFromAHandAtRevisionThree:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0003 holding a table with a hand, then taken to head."""
        upgrade_to(unmigrated_engine, "0003")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 3, 2)"))
            connection.execute(text("INSERT INTO hand_cards VALUES ('t', 'hearts', 'ace', 'skat')"))
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_keeps_the_table_and_its_hand(self, migrated):
        with migrated.connect() as connection:
            dealer = connection.execute(text("SELECT dealer FROM tables WHERE id = 't'")).scalar_one()
            cards = connection.execute(text("SELECT count(*) FROM hand_cards")).scalar_one()

        assert (dealer, cards) == (2, 1)
        assert table_names(migrated) == STORE_TABLES


class TestFromATableAtRevisionSix:
    @pytest.fixture
    def at_revision(self, unmigrated_engine):
        """A database at 0006 holding a table, then taken to its successor 0007, the revision that creates the list: its
        checks and key stand.
        """
        upgrade_to(unmigrated_engine, "0006")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 6, 2)"))
        upgrade_to(unmigrated_engine, "0007")
        return unmigrated_engine

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param(list_row(), id="kreuz-mit-2-schneider"),
            pytest.param(list_row(game="null", matadors_mit=None, matadors_count=None, schneider=False), id="null"),
            pytest.param(
                list_row(game="karo", won=False, bid=20, game_value=18, settled_value=27, score=-54), id="overbid"
            ),
        ],
    )
    def test_accepts_a_list_entry(self, at_revision, statement):
        run_in_transaction(at_revision, statement)

        with at_revision.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM game_list")).scalar_one() == 1

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param(list_row(ordinal=0), id="ordinal-below-the-first"),
            pytest.param(list_row(declarer_seat=4), id="no-seat"),
            pytest.param(list_row(game="lila"), id="unknown-game"),
            pytest.param(list_row(announcement="maybe"), id="unknown-announcement"),
            pytest.param(list_row(matadors_mit=None, matadors_count=None), id="no-matadors-outside-null"),
            pytest.param(list_row(game="null"), id="matadors-in-null"),
            pytest.param(list_row(matadors_count=None), id="matadors-without-a-count"),
            pytest.param(list_row(matadors_count=12), id="more-matadors-than-trumps"),
            pytest.param(list_row(bid=17), id="no-bid"),
            pytest.param(list_row(declarer_points=121), id="more-than-all-card-points"),
            pytest.param(list_row(seat_2_account=None), id="a-seat-without-its-account"),
            pytest.param(list_row(table_id="gone"), id="unknown-table"),
        ],
    )
    def test_the_checks_refuse_a_row_that_is_no_list_entry(self, at_revision, statement):
        with pytest.raises(IntegrityError):
            run_in_transaction(at_revision, statement)

    def test_the_schema_holds_each_ordinal_once_per_table(self, at_revision):
        run_in_transaction(at_revision, list_row())
        duplicate = list_row(score=-96)

        with pytest.raises(IntegrityError):
            run_in_transaction(at_revision, duplicate)


class TestFromChairsAtRevisionSeven:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0007 holding a table with one occupied and one free chair, then taken to head."""
        upgrade_to(unmigrated_engine, "0007")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('t', 7)"))
            connection.execute(text("INSERT INTO chairs VALUES ('t', 1, 'account-anna', 'Anna'), ('t', 2, NULL, NULL)"))
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_no_chair_is_ready(self, migrated):
        with migrated.connect() as connection:
            assert connection.execute(text("SELECT ready FROM chairs ORDER BY seat")).scalars().all() == [False, False]

    def test_an_occupied_chair_may_be_ready(self, migrated):
        run_in_transaction(migrated, text("UPDATE chairs SET ready = true WHERE seat = 1"))

        with migrated.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM chairs WHERE ready")).scalar_one() == 1

    def test_the_check_refuses_a_free_chair_that_is_ready(self, migrated):
        refused = text("UPDATE chairs SET ready = true WHERE seat = 2")

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)


class TestFromChairsAtRevisionTwentyEight:
    @pytest.fixture
    def at_revision(self, unmigrated_engine):
        """A database at 0028 holding a table with one occupied and two free chairs."""
        upgrade_to(unmigrated_engine, "0028")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('t', 7)"))
            connection.execute(
                text(
                    "INSERT INTO chairs (table_id, seat, account_id, display_name, occupant_kind)"
                    " VALUES ('t', 1, 'account-anna', 'Anna', 'person')"
                )
            )
            connection.execute(text("INSERT INTO chairs (table_id, seat) VALUES ('t', 2), ('t', 3)"))
        return unmigrated_engine

    @staticmethod
    def chair_rows(engine):
        with engine.connect() as connection:
            return connection.execute(
                text("SELECT table_id, seat, account_id, display_name, occupant_kind, ready FROM chairs ORDER BY seat")
            ).all()

    @staticmethod
    def indexed_columns(engine):
        return [index["column_names"] for index in inspect(engine).get_indexes("chairs")]

    def test_the_chairs_are_indexed_by_account_once_migrated_and_not_before(self, at_revision):
        assert ["account_id"] not in self.indexed_columns(at_revision)

        migrate(at_revision)

        assert self.indexed_columns(at_revision) == [["account_id"]]

    def test_the_index_holds_only_occupied_chairs(self, at_revision):
        migrate(at_revision)

        (index,) = inspect(at_revision).get_indexes("chairs")
        assert "IS NOT NULL" in index["dialect_options"]["postgresql_where"]

    def test_no_chair_changes_and_a_second_migration_changes_nothing(self, at_revision):
        before = self.chair_rows(at_revision)

        migrate(at_revision)
        migrate(at_revision)

        assert (self.chair_rows(at_revision), self.indexed_columns(at_revision)) == (before, [["account_id"]])


class TestFromATableAtRevisionEight:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0008 holding a table, then taken to head."""
        upgrade_to(unmigrated_engine, "0008")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 3, 2)"))
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_reads_the_table_as_live(self, migrated):
        with migrated.connect() as connection:
            row = connection.execute(text("SELECT ended_at, end_reason, empty_seconds FROM tables")).one()

        assert tuple(row) == (None, None, None)

    def test_accepts_an_end_with_its_time_reason_and_wait(self, migrated):
        run_in_transaction(
            migrated, text("UPDATE tables SET ended_at = now(), end_reason = 'empty', empty_seconds = 1800")
        )

        with migrated.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM tables WHERE ended_at IS NOT NULL")).scalar_one() == 1

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("UPDATE tables SET end_reason = 'empty', empty_seconds = 1", id="reason-without-time"),
            pytest.param("UPDATE tables SET ended_at = now(), empty_seconds = 1", id="time-without-reason"),
            pytest.param("UPDATE tables SET ended_at = now(), end_reason = 'empty'", id="empty-without-seconds"),
            pytest.param("UPDATE tables SET empty_seconds = 1", id="seconds-without-reason"),
            pytest.param(
                "UPDATE tables SET ended_at = now(), end_reason = 'closed', empty_seconds = 1", id="unknown-reason"
            ),
            pytest.param(
                "UPDATE tables SET ended_at = now(), end_reason = 'empty', empty_seconds = 0", id="no-seconds-waited"
            ),
        ],
    )
    def test_the_checks_refuse_a_row_that_is_no_end(self, migrated, statement):
        refused = text(statement)

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)


class TestFromADealtTableAtRevisionNine:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0009 holding a dealt table, then taken to head."""
        upgrade_to(unmigrated_engine, "0009")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 3, 2)"))
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_the_old_table_has_no_series(self, migrated):
        with migrated.connect() as connection:
            row = connection.execute(text("SELECT length, deals FROM series")).one()

        assert tuple(row) == (None, None)

    def test_accepts_a_series_with_its_deals(self, migrated):
        run_in_transaction(migrated, text("UPDATE series SET length = 36, deals = 36"))

        with migrated.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM series WHERE deals = 36")).scalar_one() == 1

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("UPDATE series SET length = 12", id="length-without-deals"),
            pytest.param("UPDATE series SET deals = 0", id="deals-without-length"),
            pytest.param("UPDATE series SET length = 0, deals = 0", id="no-games"),
            pytest.param("UPDATE series SET length = 4, deals = 0", id="not-a-multiple-of-three"),
            pytest.param("UPDATE series SET length = 102, deals = 0", id="beyond-the-largest"),
            pytest.param("UPDATE series SET length = 12, deals = 13", id="more-deals-than-games"),
            pytest.param("UPDATE series SET length = 12, deals = -1", id="negative-deals"),
        ],
    )
    def test_the_checks_refuse_a_row_that_is_no_series(self, migrated, statement):
        refused = text(statement)

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)


class TestFromAGameListRowAtRevisionTen:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0010 holding a game list row, then taken to head."""
        upgrade_to(unmigrated_engine, "0010")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 3, 2)"))
            connection.execute(list_row())
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_the_old_row_keeps_its_accounts_and_has_no_names(self, migrated):
        row = only_row(migrated, text("SELECT seat_1_account, seat_1_name, seat_2_name, seat_3_name FROM game_list"))

        assert row == ("account-anna", None, None, None)


class TestFromALiveTableAtRevisionEleven:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0011 holding a live table, then taken to head."""
        upgrade_to(unmigrated_engine, "0011")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('t', 1)"))
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_reads_the_table_with_no_time_since_when_nobody_was_there(self, migrated):
        with migrated.connect() as connection:
            assert connection.execute(text("SELECT empty_since FROM tables")).scalar_one() is None

    def test_stores_a_time_on_a_live_and_on_an_ended_table(self, migrated):
        run_in_transaction(migrated, text("UPDATE tables SET empty_since = now()"))
        run_in_transaction(
            migrated, text("UPDATE tables SET ended_at = now(), end_reason = 'empty', empty_seconds = 1800")
        )

        with migrated.connect() as connection:
            assert (
                connection.execute(text("SELECT count(*) FROM tables WHERE empty_since IS NOT NULL")).scalar_one() == 1
            )


class TestFromALiveAndAnEndedTableAtRevisionTwelve:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0012 holding a live and an ended table, then taken to head."""
        upgrade_to(unmigrated_engine, "0012")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version) VALUES ('live', 1)"))
            connection.execute(
                text(
                    "INSERT INTO tables (id, version, ended_at, end_reason, empty_seconds)"
                    " VALUES ('ended', 2, now(), 'empty', 1800)"
                )
            )
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_both_tables_read_the_switch_off(self, migrated):
        with migrated.connect() as connection:
            rows = connection.execute(text("SELECT table_id, show_running_points FROM series ORDER BY table_id")).all()

        assert [tuple(row) for row in rows] == [("ended", False), ("live", False)]

    def test_accepts_the_switch_on(self, migrated):
        run_in_transaction(migrated, text("UPDATE series SET show_running_points = true WHERE table_id = 'live'"))

        with migrated.connect() as connection:
            assert connection.execute(
                text("SELECT show_running_points FROM series WHERE table_id = 'live'")
            ).scalar_one()

    def test_refuses_a_missing_switch(self, migrated):
        refused = text("UPDATE series SET show_running_points = NULL")

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)


class TestFromALiveTableAndAGameAtRevisionThirteen:
    @pytest.fixture
    def migrated(self, unmigrated_engine):
        """A database at 0013 holding a table in play and a game list row, then taken to head."""
        upgrade_to(unmigrated_engine, "0013")
        with unmigrated_engine.begin() as connection:
            connection.execute(text("INSERT INTO tables (id, version, dealer) VALUES ('t', 3, 2)"))
            connection.execute(list_row())
        migrate(unmigrated_engine)
        return unmigrated_engine

    def test_the_table_plays_without_kontra_and_the_row_names_no_word(self, migrated):
        with migrated.connect() as connection:
            options = connection.execute(text("SELECT kontra_sayer, kontra_reach, kontra_deadline FROM series")).one()
            word = connection.execute(text("SELECT kontra_word FROM game_list")).scalar_one()

        assert (tuple(options), word) == ((None, None, None), None)

    def test_the_migrated_schema_is_the_one_the_store_writes_to(self, migrated):
        with migrated.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), metadata) == []

    def test_accepts_the_three_options_and_a_word_of_the_list_row(self, migrated):
        run_in_transaction(
            migrated,
            text(
                "UPDATE series SET kontra_sayer = 'bidders-only', kontra_reach = 'up-to-hirsch',"
                " kontra_deadline = 'own-card'"
            ),
        )
        run_in_transaction(migrated, text("UPDATE game_list SET kontra_word = 'hirsch'"))

        row = only_row(
            migrated, text("SELECT kontra_sayer, kontra_reach, kontra_deadline, kontra_word FROM series, game_list")
        )
        assert row == ("bidders-only", "up-to-hirsch", "own-card", "hirsch")

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("UPDATE series SET kontra_sayer = 'any-opponent'", id="one-option-alone"),
            pytest.param(
                "UPDATE series SET kontra_sayer = 'any-opponent', kontra_reach = 'kontra-re'", id="two-options-alone"
            ),
            pytest.param(
                "UPDATE series SET kontra_sayer = 'anyone', kontra_reach = 'kontra-re', kontra_deadline = 'own-card'",
                id="unknown-sayer",
            ),
            pytest.param(
                "UPDATE series SET kontra_sayer = 'any-opponent', kontra_reach = 'all', kontra_deadline = 'own-card'",
                id="unknown-reach",
            ),
            pytest.param(
                "UPDATE series SET kontra_sayer = 'any-opponent', kontra_reach = 'kontra-re',"
                " kontra_deadline = 'never'",
                id="unknown-deadline",
            ),
            pytest.param("UPDATE game_list SET kontra_word = 'bock'", id="unknown-list-word"),
        ],
    )
    def test_the_checks_refuse_what_is_no_kontra_option_or_list_word(self, migrated, statement):
        refused = text(statement)

        with pytest.raises(IntegrityError):
            run_in_transaction(migrated, refused)
