"""What the dry run of one person's erasure counts, over the scene the export reads too, on real Postgres."""

from datetime import timedelta

import pytest
from agents.calling import CallOutcome, EndedCall
from sqlalchemy import func, select
from webauth.ports import AccountKind, OthersAction

from skat.store.accounts import PostgresAccounts
from skat.store.schema import accounts
from skat.store.tables import PostgresTableTransactions
from skat.table.member_place import BookEntry, OpenInvitation
from skat.table.records import (
    Ending,
    EndReason,
    HandProgress,
    Receipt,
    SeatHeld,
    TableId,
)
from skat.table.rules import CREATE_TABLE_COMMAND
from tests.support.played_game import a_hand_with_an_open_chair_and_the_others_yes, table_in
from tests.support.seated_tables import a_table
from tests.support.seeded_people import (
    ANNA,
    ANNAS_KINDS,
    ANNAS_OTHERS,
    AT,
    MOZART,
    MOZARTS_KINDS,
    MOZARTS_OTHERS,
    census_of,
    end_the_running_hand,
    hers,
    of_others,
    own,
    scene_of_a_running_hand,
    seed_people,
    store_record,
)
from tests.support.table_rows import every_row, statements_of, store_tables_touched

pytestmark = pytest.mark.integration

REDACT, END = OthersAction.REDACT, OthersAction.END


@pytest.mark.parametrize(
    ("subject", "kinds", "others"),
    [
        pytest.param(ANNA, ANNAS_KINDS, ANNAS_OTHERS, id="a person"),
        pytest.param(MOZART, MOZARTS_KINDS, MOZARTS_OTHERS, id="an agent shown by another name than its username"),
    ],
)
def test_every_row_that_names_the_subject_is_counted_as_hers_or_as_what_others_keep(engine, subject, kinds, others):
    seed_people(engine)

    counts = census_of(engine, subject)

    assert (own(counts), of_others(counts)) == (kinds, others)


INVITER, OWNER, AGENT = "subject-inviter", "subject-owner", "subject-agent"
EXPIRES = AT
OPEN, RUN_OUT, ENDED = "open", "run out", "ended"


def book_entry_in(state: str) -> BookEntry:
    table_id = TableId("0" * 32)
    if state == ENDED:
        return BookEntry(table_id, AGENT, ended_call=EndedCall(inviter=INVITER, outcome=CallOutcome.BUSY, at=EXPIRES))
    return BookEntry(table_id, AGENT, invitation=OpenInvitation("invitation", EXPIRES, OWNER, INVITER))


@pytest.mark.parametrize(
    ("subject", "state", "invitations", "others"),
    [
        pytest.param(INVITER, OPEN, 0, {("invitation", END): 1}, id="her open call as inviter"),
        pytest.param(INVITER, RUN_OUT, 0, {("invitation", REDACT): 1}, id="her run-out call as inviter"),
        pytest.param(INVITER, ENDED, 0, {("invitation", REDACT): 1}, id="her ended call as inviter"),
        pytest.param(OWNER, OPEN, 0, {("invitation", END): 1}, id="her open call as owner"),
        pytest.param(OWNER, RUN_OUT, 0, {("invitation", REDACT): 1}, id="her run-out call as owner"),
        pytest.param(OWNER, ENDED, 0, {}, id="an ended call stores no owner"),
        pytest.param(AGENT, OPEN, 1, {("invitation", END): 1}, id="an open call to the agent"),
        pytest.param(AGENT, RUN_OUT, 1, {}, id="a run-out call to the agent"),
        pytest.param(AGENT, ENDED, 1, {}, id="an ended call to the agent"),
    ],
)
def test_a_call_counts_as_ending_only_while_it_is_open(engine, subject, state, invitations, others):
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, a_table())
        transaction.save_book_entry(book_entry_in(state))
    now = EXPIRES if state == RUN_OUT else EXPIRES - timedelta(seconds=1)

    counts = census_of(engine, subject, now)

    assert (own(counts)["invitation"], of_others(counts)) == (invitations, others)


def test_a_chair_she_left_and_took_back_counts_as_hers_and_as_the_tables_record(engine):
    back = "account-middlehand"
    record = table_in(HandProgress(seats_held=frozenset({SeatHeld(back, 1)})))
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, record, played_at=AT)

    counts = census_of(engine, back)

    assert (own(counts)["chair"], of_others(counts)[("chair", REDACT)]) == (1, 1)


def test_an_ended_table_that_stores_no_name_of_hers_adds_no_table_and_her_receipt_still_counts(engine):
    record = a_table()
    with engine.begin() as connection:
        PostgresAccounts(connection).create_for_subject("account-anna", "Anna", "user", AccountKind.PERSON)
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, record, opener="Anna")
        transaction.add_receipt(Receipt("account-anna", "a-1", CREATE_TABLE_COMMAND, "{}", record.id))
        transaction.end_table(record.id, AT, Ending(EndReason.CLOSED, closed_by_name="Benedikt"))

    counts = census_of(engine, "account-anna")

    assert (own(counts)["receipt"], of_others(counts)) == (1, {})


def test_an_unknown_subject_counts_zeros_and_gets_no_account(engine):
    seed_people(engine)
    with engine.connect() as connection:
        before = connection.execute(select(func.count()).select_from(accounts)).scalar_one()

    counts = census_of(engine, "subject-nobody")

    assert (own(counts), of_others(counts)) == (hers(), {})
    with engine.connect() as connection:
        assert connection.execute(select(func.count()).select_from(accounts)).scalar_one() == before


@pytest.mark.parametrize(
    "her_agent_alone_sits",
    [pytest.param(False, id="she sits"), pytest.param(True, id="only her agent sits")],
)
def test_a_hand_her_leaving_would_end_is_counted_and_keeps_running(engine, her_agent_alone_sits):
    record = a_hand_with_an_open_chair_and_the_others_yes(her_agent_alone_sits=her_agent_alone_sits)
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, record, played_at=AT)
    before = every_row(engine)

    counts = census_of(engine, "account-middlehand")

    assert of_others(counts)[("hand", END)] == 1
    assert every_row(engine) == before


@pytest.mark.parametrize("subject", [ANNA, MOZART])
def test_a_count_changes_no_row_of_any_table(engine, subject):
    seed_people(engine)
    before = every_row(engine)

    census_of(engine, subject)

    assert every_row(engine) == before


def test_a_hand_that_ends_after_the_counts_first_statement_is_not_in_it(postgres_template):
    with scene_of_a_running_hand(postgres_template) as (engine, writer):

        def end_after_the_first(sent):
            if sent == 1:
                end_the_running_hand(writer)

        _, counts = statements_of(engine, lambda: census_of(engine, ANNA), end_after_the_first)

    assert (own(counts)["auction_plan"], of_others(counts).get(("game", REDACT), 0)) == (1, 0)


def test_a_dry_run_reads_no_games_cards(engine):
    seed_people(engine)

    with store_tables_touched(engine) as touched:
        census_of(engine, ANNA)

    assert "game_list" in touched
    assert "game_cards" not in touched
