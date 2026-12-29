"""What the erasure of one person or agent leaves in every place Skat keeps, over the scene the export and the dry run
read too, on real Postgres.
"""

import itertools
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from string import hexdigits

import pytest
from agents.calling import BookEntry
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from webauth.admission import AppRole
from webauth.ports import AccountKind

from skat.store.schema import chairs, member_book, tables, web_push_subscriptions
from skat.store.sign_in import PostgresSignInStores
from skat.store.tables import PostgresTableTransactions
from skat.table.game_list import standings_of
from skat.table.member_place import Acceptance
from skat.table.records import (
    Actor,
    CreateTable,
    FormerHolder,
    HandProgress,
    OccupantKind,
    Receipt,
    Refusal,
    SeatHeld,
    SitDown,
    TableId,
)
from skat.table.rules import CREATE_TABLE_COMMAND, current_series_of
from skat.table.send_away import SEND_AWAY_COMMAND
from skat.table.service import TableService
from skat.web.sign_in import LoggingAuditSink
from tests.support.attendance import streaming
from tests.support.calls import open_invitation
from tests.support.played_game import a_hand_with_an_open_chair_and_the_others_yes, an_entry, table_in
from tests.support.seeded_people import (
    AGENTS,
    ANNA,
    ANNAS_KINDS,
    ANNAS_OTHERS,
    AT,
    BACH,
    BEFORE_THE_CALLS_RUN_OUT,
    BENEDIKT,
    CLEOPATRA,
    CLOSED,
    HAYDN,
    HERS_ONLY,
    LEFT,
    LISZT,
    MOZART,
    MOZART_USERNAME,
    MOZARTS,
    MOZARTS_INVITATION,
    MOZARTS_KINDS,
    MOZARTS_OTHERS,
    MOZARTS_OWNER,
    OPENED,
    RUNNING,
    SERIES,
    a_table_holding_only_a_game_of_hers,
    census_of,
    end_the_running_hand,
    hers,
    holdings_on,
    of_others,
    own,
    seed_an_ended_table_she_opened,
    seed_people,
    store_record,
)
from tests.support.table_rows import (
    WorkInAThread,
    chair_columns,
    every_row,
    keyed_rows,
    rows_of,
    statements_of,
    store_tables_touched,
    text_cells,
    wait_until_a_session_waits_for_a_lock,
)

pytestmark = pytest.mark.integration

ENDED_TABLE_DAYS = 7
# What the namesake's table stores of another account shown as Anna.
THE_NAMESAKES_CELLS = Counter({("tables.opener_name", "Anna"): 1, ("chairs.former_holder_name", "Anna"): 1})


def erase(engine, subject, **holdings):
    return holdings_on(engine, **holdings).erase(subject)


def cells_naming(engine, subject: str, names: set[str]) -> Counter[tuple[str, str]]:
    """Every stored text that holds the subject or is one of the names, by its column."""
    return Counter((column, value) for column, value in text_cells(engine) if subject in value or value in names)


def assert_names_nothing_of_anna(engine, *, beside: Counter[tuple[str, str]] | None = None) -> None:
    assert cells_naming(engine, ANNA, {"Anna"}) == THE_NAMESAKES_CELLS + (beside or Counter())


@pytest.mark.parametrize(
    ("subject", "names", "left"),
    [
        pytest.param(ANNA, {"Anna"}, THE_NAMESAKES_CELLS, id="a person, but for a namesake's two cells"),
        pytest.param(MOZART, {MOZART_USERNAME, "Mozart"}, Counter(), id="an agent shown by another name"),
    ],
)
def test_no_text_column_names_the_subject_after_an_erasure(engine, subject, names, left):
    seed_people(engine)

    erase(engine, subject)

    assert cells_naming(engine, subject, names) == left


# What the writes to a row others keep may change, per table; a saved table's row changes as a stand-up changes it too.
OF_OTHERS_ROWS = {
    "chairs": {
        "turn_state_account",
        "turn_state_stopped",
        "turn_state_thinking",
        "turn_state_at",
        "continue_account",
        "keep_account",
        "keep_days",
        "held_in_hand",
        "former_holder_name",
    },
    "member_book": {"invitation_id", "invitation_expires_at", "owner_account", "inviter_account", "ended_outcome"},
    "game_list": {"seat_1_account", "seat_2_account", "seat_3_account", "seat_1_name", "seat_2_name", "seat_3_name"},
    "passed_in_hands": {
        "seat_1_account",
        "seat_2_account",
        "seat_3_account",
        "seat_1_name",
        "seat_2_name",
        "seat_3_name",
    },
    "receipts": {"holder", "payload"},
    "tables": {"opener_name", "closed_by_name"},
}
OF_A_STAND_UP = {
    "tables": {"version", "waiting_since", "ask_due_at", "traceparent", "traceparent_version"},
    "hands": {"abort_yes_seats", "give_up_asked_by", "give_up_declined_by"},
    "series": {"end_proposer", "end_accepter", "end_agreed", "end_asked_at", "end_refused_by"},
}
# The columns a stand-up changes at the chair it frees.
FREED_CHAIR = {
    "account_id",
    "display_name",
    "occupant_kind",
    "owner_account",
    "seated_at",
    "ready",
    "ready_settings",
}
# A table's row is keyed by its id; every other row of a table's by its table id first.
ROWS_THAT_GO = {
    ANNA: {
        "accounts": {(ANNA,)},
        "rule_sets": {("a" * 32,)},
        "auction_plans": {(RUNNING, 1)},
        "chair_holds": {(RUNNING, ANNA)},
        "receipts": {(ANNA, "a-1"), (ANNA, "a-2"), (ANNA, "a-3")},
    },
    MOZART: {"accounts": {(MOZART,)}, "member_book": {(OPENED, MOZART)}},
}


@pytest.mark.parametrize(
    ("subject", "saved", "freed"),
    [
        pytest.param(ANNA, {RUNNING, SERIES, AGENTS}, {(RUNNING, 1), (SERIES, 2), (AGENTS, 2)}, id="a person"),
        pytest.param(MOZART, {MOZARTS}, {(MOZARTS, 1)}, id="an agent"),
    ],
)
def test_no_other_row_is_gone_and_a_kept_row_changes_only_where_it_named_the_subject(engine, subject, saved, freed):
    seed_people(engine)
    before = keyed_rows(engine)

    erase(engine, subject)

    after = keyed_rows(engine)
    gone = {name: rows.keys() - after[name].keys() for name, rows in before.items() if rows.keys() - after[name].keys()}
    push_of_hers = {(key,) for (key,), row in before["web_push_subscriptions"].items() if row["account_id"] == subject}
    assert gone == ROWS_THAT_GO[subject] | ({"web_push_subscriptions": push_of_hers} if push_of_hers else {})
    for name, rows in before.items():
        for key, row in rows.items():
            if key not in after[name]:
                continue
            changed = {column for column, value in row.items() if after[name][key][column] != value}
            table_id = row.get("table_id", row.get("id"))
            allowed = OF_OTHERS_ROWS.get(name, set()) | (OF_A_STAND_UP.get(name, set()) if table_id in saved else set())
            if name == "chairs" and key in freed:
                allowed = allowed | FREED_CHAIR
            assert changed <= allowed, (name, key)


@pytest.mark.parametrize(
    ("subject", "kinds", "others"),
    [
        pytest.param(ANNA, ANNAS_KINDS, ANNAS_OTHERS, id="a person"),
        pytest.param(MOZART, MOZARTS_KINDS, MOZARTS_OTHERS, id="an agent"),
    ],
)
def test_an_erasure_answers_the_counts_of_the_dry_run_before_it_and_leaves_a_dry_run_of_zeros(
    engine, subject, kinds, others
):
    seed_people(engine)
    counted = census_of(engine, subject)

    erased = erase(engine, subject)

    assert (own(erased), of_others(erased)) == (own(counted), of_others(counted)) == (kinds, others)
    again = census_of(engine, subject)
    assert (own(again), of_others(again)) == (hers(), {})


def test_an_erasure_of_an_unknown_subject_answers_zeros_and_makes_no_account(engine):
    seed_people(engine)
    before = every_row(engine)

    erased = erase(engine, "subject-nobody")

    assert (own(erased), of_others(erased)) == (hers(), {})
    assert every_row(engine) == before


def test_an_erasure_leaves_an_ended_table_that_stores_no_name_of_hers_as_it_is_and_tells_of_no_change(engine):
    seed_an_ended_table_she_opened(engine)
    before = keyed_rows(engine)["tables"]
    left = []

    erase(engine, ANNA, tell_left=left.append)

    assert keyed_rows(engine)["tables"] == before
    assert [departed.changed_tables for departed in left] == [frozenset()]


def test_an_erasure_reads_no_games_cards_and_the_export_shows_them(engine):
    seed_people(engine)
    shown = holdings_on(engine).export(ANNA).data["games"]

    with store_tables_touched(engine) as touched:
        erase(engine, ANNA)

    assert any(game.get("cards") for game in shown)
    assert "game_list" in touched
    assert "game_cards" not in touched


def seats_of(engine, table_name: str, table_id: str) -> list[tuple[tuple[str, str | None], ...]]:
    """The account and name of each seat of each stored row of the table's games or passed-in hands, in order."""
    rows = keyed_rows(engine)[table_name]
    return [
        tuple((row[f"seat_{seat}_account"], row[f"seat_{seat}_name"]) for seat in (1, 2, 3))
        for key, row in sorted(rows.items())
        if key[0] == table_id
    ]


def play_in_a_second_series(engine) -> None:
    """A game of the SERIES table's next series, with Anna at it as in its first."""
    with PostgresTableTransactions(engine).begin() as transaction:
        table = transaction.locked_table(TableId(SERIES))
        assert table.series is not None
        following = replace(table.series, number=2, deals=1, end_proposal=None)
        entry = table.game_list[0]
        transaction.save_table(
            replace(table, version=table.version + 1, series=following, game_list=(entry,), passed_in_hands=()),
            played_at=AT,
        )


def marks_at(engine, table_id: str) -> set[str]:
    """The account that stands at the seat without a name, in every game and passed-in hand of the table."""
    names = ("game_list", "passed_in_hands")
    return {
        account for name in names for row in seats_of(engine, name, table_id) for account, shown in row if shown is None
    }


def test_the_games_and_passed_in_hands_of_one_table_hold_one_mark_and_another_table_holds_another(engine):
    seed_people(engine)
    end_the_running_hand(engine)
    play_in_a_second_series(engine)
    before = keyed_rows(engine)
    listed = PostgresTableTransactions(engine)
    with listed.begin() as transaction:
        first_series = transaction.table(TableId(SERIES))

    erase(engine, ANNA)

    (series_mark,), (running_mark,) = marks_at(engine, SERIES), marks_at(engine, RUNNING)
    assert series_mark != running_mark
    assert [len(mark) == 32 and set(mark) <= set(hexdigits) for mark in (series_mark, running_mark)] == [True, True]
    assert len([each for name in ("game_list", "passed_in_hands") for each in seats_of(engine, name, SERIES)]) == 4
    with listed.begin() as transaction:
        marked_series = transaction.table(TableId(SERIES))
    assert first_series is not None
    assert marked_series is not None
    standings = standings_of(current_series_of(first_series))
    expected = [
        replace(each, account_id=series_mark, display_name=None) if each.account_id == ANNA else each
        for each in standings
    ]
    assert set(standings_of(current_series_of(marked_series))) == set(expected)
    assert before["game_cards"] == keyed_rows(engine)["game_cards"]


def test_a_send_away_of_the_erased_agent_names_the_mark_standing_at_its_seat_of_that_table(engine):
    seed_people(engine)
    named = f"{MOZARTS}:{MOZART}"
    with PostgresTableTransactions(engine).begin() as transaction:
        transaction.add_receipt(
            Receipt(BENEDIKT, "b-5", SEND_AWAY_COMMAND, named, TableId(MOZARTS), Refusal.NOT_SEATED)
        )

    erase(engine, MOZART)

    (mark,) = marks_at(engine, MOZARTS)
    assert keyed_rows(engine)["receipts"][(BENEDIKT, "b-5")]["payload"] == f"{MOZARTS}:{mark}"


@pytest.mark.parametrize(
    ("now", "called_off"),
    [
        pytest.param(BEFORE_THE_CALLS_RUN_OUT, {LISZT}, id="the agent of an open call, not of an ended one"),
        pytest.param(AT, set(), id="no agent of a run out call"),
    ],
)
def test_an_erasure_tells_of_the_calls_of_hers_that_still_ran(engine, now, called_off):
    seed_people(engine)
    left = []

    erase(engine, ANNA, now=now, tell_left=left.append)

    assert [departed.called_off for departed in left] == [called_off]


def a_game_without_her():
    entry = an_entry((BENEDIKT, "subject-newcomer", CLEOPATRA))
    return replace(entry, seat_names=("Benedikt", "Newcomer", "Cleopatra"))


def test_the_next_finished_game_stands_behind_the_marked_ones(engine):
    seed_people(engine)
    erase(engine, ANNA)
    transactions = PostgresTableTransactions(engine)

    with transactions.begin() as transaction:
        table = transaction.locked_table(TableId(SERIES))
        following = a_game_without_her()
        transaction.save_table(
            replace(table, version=table.version + 1, game_list=(*table.game_list, following)), played_at=AT
        )

    with transactions.begin() as transaction:
        stored = transaction.table(TableId(SERIES))
    assert [entry.seat_accounts[1] for entry in stored.game_list] == [
        *[entry.seat_accounts[1] for entry in table.game_list],
        "subject-newcomer",
    ]
    assert ANNA not in [account for entry in stored.game_list for account in entry.seat_accounts]


HAYDN_AT_THE_TABLE = Actor(HAYDN, "Haydn", OccupantKind.AGENT, ANNA)
MOZART_AT_THE_TABLE = Actor(MOZART, "Mozart", OccupantKind.AGENT, MOZARTS_OWNER)


def test_her_chair_and_her_agents_are_free_and_an_accept_of_an_older_invitation_is_refused(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    invitation = open_invitation(TableId(AGENTS), "invitation-to-haydn", AT, ANNA, BENEDIKT)
    with transactions.begin() as transaction:
        transaction.save_book_entry(TableId(AGENTS), HAYDN, BookEntry(epoch=2, invitation=invitation))

    erase(engine, ANNA)

    freed = [(RUNNING, 1), (SERIES, 2), (AGENTS, 2)]
    assert [chair_columns(engine, table_id, chairs.c.account_id)[seat] for table_id, seat in freed] == [(None,)] * 3
    service = TableService(transactions, now=lambda: BEFORE_THE_CALLS_RUN_OUT)
    refused = service.accept_invitation(
        HAYDN_AT_THE_TABLE, ANNA, Acceptance(AGENTS, "invitation-to-haydn", 2), streaming([ANNA])
    )
    assert refused.refusal is not None
    with transactions.begin() as transaction:
        assert transaction.locked_book_entry(TableId(AGENTS), HAYDN).epoch == 3
    assert chair_columns(engine, AGENTS, chairs.c.account_id)[2] == (None,)


def test_the_erased_agent_has_no_row_so_a_late_accept_is_refused(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)

    erase(engine, MOZART)

    service = TableService(transactions, now=lambda: BEFORE_THE_CALLS_RUN_OUT)
    refused = service.accept_invitation(
        MOZART_AT_THE_TABLE, MOZARTS_OWNER, Acceptance(OPENED, MOZARTS_INVITATION, 3), streaming([MOZARTS_OWNER])
    )
    assert refused.refusal is not None
    with transactions.begin() as transaction:
        assert transaction.locked_book_entry(TableId(OPENED), MOZART) is None


LEAVER, OTHER = "account-middlehand", "account-rearhand"


def sit(service, table_id: TableId, number: int, seat: int) -> None:
    newcomer = Actor(f"account-newcomer-{number}", "Newcomer")
    sat = service.sit(newcomer, SitDown(f"sit-{number}", table_id.value, seat), streaming([newcomer.account_id]))
    assert sat is not None
    assert sat.refusal is None


def test_a_hand_her_leaving_ends_is_not_scored_and_the_sit_that_fills_the_third_chair_deals(engine):
    record = a_hand_with_an_open_chair_and_the_others_yes(her_agent_alone_sits=False)
    transactions = PostgresTableTransactions(engine)
    with transactions.begin() as transaction:
        store_record(transaction, record, played_at=AT)
    service = TableService(transactions)

    erase(engine, LEAVER)

    with transactions.begin() as transaction:
        ended = transaction.table(record.id)
    assert (ended.hand, ended.game_list) == (None, record.game_list)
    sit(service, record.id, 1, 3)
    with transactions.begin() as transaction:
        assert transaction.table(record.id).hand is None
    sit(service, record.id, 2, 1)
    with transactions.begin() as transaction:
        assert transaction.table(record.id).hand is not None


def test_her_own_yes_beside_one_who_said_nothing_leaves_the_hand_running(engine):
    record = a_hand_with_an_open_chair_and_the_others_yes(her_agent_alone_sits=False)
    record = replace(record, progress=replace(record.progress, abort_yes=frozenset({1})))
    transactions = PostgresTableTransactions(engine)
    with transactions.begin() as transaction:
        store_record(transaction, record, played_at=AT)

    erase(engine, LEAVER)

    with transactions.begin() as transaction:
        after = transaction.table(record.id)
    assert after.hand == record.hand
    assert after.progress.abort_yes == frozenset()


def test_another_leavers_name_stays_on_a_chair_she_left_before_him(engine):
    progress = HandProgress(
        seats_held=frozenset({SeatHeld(LEAVER, 1), SeatHeld("account-otto", 1)}),
        former_holders=frozenset({FormerHolder(1, "Otto")}),
    )
    record = table_in(progress)
    record = replace(
        record, chairs=tuple(replace(chair, occupant=None) if chair.seat == 1 else chair for chair in record.chairs)
    )
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, record, played_at=AT)

    erase(engine, LEAVER)

    columns = (chairs.c.held_in_hand, chairs.c.former_holder_name)
    assert chair_columns(engine, record.id.value, *columns)[1] == (["account-otto"], "Otto")


class InterruptionError(Exception):
    pass


def test_a_failure_after_any_statement_of_the_erasure_changes_no_row(engine):
    seed_people(engine)
    before = every_row(engine)

    for failing in itertools.count(1):

        def fail(sent, failing=failing):
            if sent == failing:
                raise InterruptionError

        try:
            statements_of(engine, lambda: erase(engine, ANNA), fail)
        except InterruptionError:
            assert every_row(engine) == before, f"after statement {failing}"
        else:
            break

    assert every_row(engine) != before


def started(work) -> WorkInAThread:
    thread = WorkInAThread(work)
    thread.start()
    return thread


def test_a_game_that_ends_at_a_table_holding_only_a_game_of_hers_is_kept_and_names_her_nowhere(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    with transactions.begin() as transaction:
        store_record(transaction, a_table_holding_only_a_game_of_hers(), played_at=AT)

    with transactions.begin() as ending:
        table = ending.locked_table(TableId(HERS_ONLY))
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)
        following = a_game_without_her()
        ending.save_table(
            replace(table, version=table.version + 1, game_list=(*table.game_list, following)), played_at=AT
        )

    erasure.join()
    assert len(seats_of(engine, "game_list", HERS_ONLY)) == 2
    assert_names_nothing_of_anna(engine)


def test_an_agents_standing_read_and_an_erasure_both_finish(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    service = TableService(transactions, now=lambda: BEFORE_THE_CALLS_RUN_OUT)
    push_of_hers = select(web_push_subscriptions).where(web_push_subscriptions.c.account_id == ANNA)

    with engine.begin() as holder:
        holder.execute(push_of_hers.with_for_update())
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)
        standing = started(lambda: service.standings_of(BACH, serves_view=False, streaming=None))
        wait_until_a_session_waits_for_a_lock(engine, standing, sessions=2)

    erasure.join()
    standing.join()
    assert len(standing.outcome) == 1
    assert_names_nothing_of_anna(engine)


def test_the_sweep_that_forgets_a_table_she_closed_and_an_erasure_both_finish(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    with transactions.begin() as transaction:
        transaction.add_receipt(Receipt(ANNA, "a-4", CREATE_TABLE_COMMAND, "{}", TableId(CLOSED)))
    forgetting = TableService(transactions, now=lambda: AT + timedelta(days=ENDED_TABLE_DAYS + 1))

    with transactions.begin() as holder:
        holder.locked_book_entries_at(TableId(SERIES))
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)
        sweep = started(lambda: forgetting.server_steps().forget_ended_tables(ENDED_TABLE_DAYS))
        wait_until_a_session_waits_for_a_lock(engine, sweep, sessions=2)

    erasure.join()
    sweep.join()
    assert not any(rows_of(engine, CLOSED).values())
    assert_names_nothing_of_anna(engine)


def test_a_second_erasure_waits_for_the_first_and_reads_zeros(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)

    with transactions.begin() as holder:
        holder.locked_table(TableId(RUNNING))
        first = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, first)
        second = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, second, sessions=2)

    first.join()
    second.join()
    (counted,), (again,) = first.outcome, second.outcome
    assert (own(counted), of_others(counted)) == (ANNAS_KINDS, ANNAS_OTHERS)
    assert (own(again), of_others(again)) == (hers(), {})


def test_a_sign_in_during_an_erasure_waits_and_then_opens_a_fresh_account(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    stores = PostgresSignInStores(engine, audit=LoggingAuditSink())

    def sign_in():
        with stores.transaction() as entry:
            if entry.accounts.get(ANNA) is None:
                entry.accounts.create_for_subject(ANNA, "Anna", AppRole.USER, AccountKind.PERSON)

    with transactions.begin() as holder:
        holder.locked_table(TableId(RUNNING))
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)
        signing_in = started(sign_in)
        wait_until_a_session_waits_for_a_lock(engine, signing_in, sessions=2)

    erasure.join()
    signing_in.join()
    assert_names_nothing_of_anna(engine, beside=Counter({("accounts.id", ANNA): 1, ("accounts.username", "Anna"): 1}))


def test_a_table_she_sits_down_at_while_the_erasure_waits_is_erased_too(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    service = TableService(transactions)
    anna = Actor(ANNA, "Anna")

    with transactions.begin() as holder:
        holder.locked_table(TableId(RUNNING))
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)
        opened = service.create(Actor(BENEDIKT, "Benedikt"), CreateTable(command_id="open-later", series_length=3))
        assert service.sit(anna, SitDown("sit-later", opened.id, 2), streaming([ANNA])).refusal is None

    erasure.join()
    assert chair_columns(engine, opened.id, chairs.c.account_id)[2] == (None,)
    assert_names_nothing_of_anna(engine)


def locks_at_once(engine, row) -> bool:
    """Whether another session can lock the row the query selects right away."""
    try:
        with engine.begin() as connection:
            connection.execute(row.with_for_update(nowait=True))
    except OperationalError:
        return False
    return True


def test_the_tables_are_locked_in_id_order(engine):
    seed_people(engine)
    with engine.begin() as connection:
        # A rewritten row lies behind the others, so a lock statement without an order would meet it last.
        connection.execute(update(tables).where(tables.c.id == SERIES).values(version=tables.c.version))
    transactions = PostgresTableTransactions(engine)

    with transactions.begin() as holder:
        holder.locked_table(TableId(SERIES))
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)

        higher = [
            locks_at_once(engine, select(tables.c.id).where(tables.c.id == table_id))
            for table_id in (LEFT, AGENTS, OPENED, CLOSED)
        ]
        lower = locks_at_once(engine, select(tables.c.id).where(tables.c.id == RUNNING))

    erasure.join()
    assert (higher, lower) == ([True] * 4, False)


def test_the_book_rows_are_locked_in_the_order_of_their_tables(engine):
    seed_people(engine)
    transactions = PostgresTableTransactions(engine)
    with transactions.begin() as transaction:
        transaction.save_book_entry(TableId(AGENTS), BACH, BookEntry(epoch=1))
        transaction.save_book_entry(TableId(SERIES), BACH, transaction.locked_book_entry(TableId(SERIES), BACH))

    with transactions.begin() as holder:
        holder.locked_book_entry(TableId(SERIES), BACH)
        erasure = started(lambda: erase(engine, ANNA))
        wait_until_a_session_waits_for_a_lock(engine, erasure)

        higher = locks_at_once(
            engine,
            select(member_book.c.table_id).where(member_book.c.table_id == AGENTS, member_book.c.agent_account == BACH),
        )

    erasure.join()
    assert higher
