import pytest
from agents.calling import CallOutcome
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.store.tables import PostgresTableTransactions
from skat.table.records import TableId
from tests.support.migrations import upgrade_to

pytestmark = pytest.mark.postgres

TABLE = "0123456789abcdef0123456789abcdef"
ENDED_BY_AN_ACCEPT = (
    "INSERT INTO member_book (table_id, agent_account, epoch, invitation_id, invitation_expires_at, owner_account,"
    " inviter_account, ended_outcome) VALUES (:table, 'account-mozart', 3, 'invitation', now(), 'account-anna',"
    " 'account-ben', 'busy')"
)
ENDED_WITH_NO_INVITATION = (
    "INSERT INTO member_book (table_id, agent_account, epoch, invitation_expires_at, inviter_account, ended_outcome)"
    " VALUES (:table, 'account-bach', 0, now(), 'account-ben', 'owner-absent')"
)
HALF_AN_INVITATION = (
    "INSERT INTO member_book (table_id, agent_account, invitation_id) VALUES (:table, 'account-cleo', 'invitation')"
)
AN_OUTCOME_WITHOUT_ITS_CALLER = (
    "INSERT INTO member_book (table_id, agent_account, invitation_expires_at, ended_outcome)"
    " VALUES (:table, 'account-dora', now(), 'busy')"
)


@pytest.fixture
def before_the_upgrade(unmigrated_engine):
    """A database at 0073 holding an invitation that an accept ended, as the release before wrote it."""
    upgrade_to(unmigrated_engine, "0073")
    with unmigrated_engine.begin() as connection:
        connection.execute(text("INSERT INTO tables (id, version) VALUES (:table, 1)"), {"table": TABLE})
        connection.execute(text(ENDED_BY_AN_ACCEPT), {"table": TABLE})
    return unmigrated_engine


def stored_rows(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT * FROM member_book ORDER BY agent_account")).all()


def test_a_row_the_release_before_wrote_stays_as_it_is_and_reads_as_an_ended_call(before_the_upgrade):
    before = stored_rows(before_the_upgrade)

    upgrade_to(before_the_upgrade, "head")

    with PostgresTableTransactions(before_the_upgrade).begin() as transaction:
        entry = transaction.locked_book_entry(TableId(TABLE), "account-mozart")
    assert stored_rows(before_the_upgrade) == before
    assert (entry.invitation, entry.ended_call.inviter, entry.ended_call.outcome) == (
        None,
        "account-ben",
        CallOutcome.BUSY,
    )


def test_the_store_admits_an_ended_call_with_no_invitation_and_reads_it_back(before_the_upgrade):
    upgrade_to(before_the_upgrade, "head")
    with before_the_upgrade.begin() as connection:
        connection.execute(text(ENDED_WITH_NO_INVITATION), {"table": TABLE})

    with PostgresTableTransactions(before_the_upgrade).begin() as transaction:
        entry = transaction.locked_book_entry(TableId(TABLE), "account-bach")

    assert (entry.invitation, entry.ended_call.inviter, entry.ended_call.outcome) == (
        None,
        "account-ben",
        CallOutcome.OWNER_AWAY,
    )


@pytest.mark.parametrize(
    "insertion",
    [
        pytest.param(HALF_AN_INVITATION, id="an-invitation-with-only-its-id"),
        pytest.param(AN_OUTCOME_WITHOUT_ITS_CALLER, id="an-outcome-with-no-inviter"),
    ],
)
def test_the_store_refuses_a_row_that_is_neither_an_invitation_nor_an_ended_call(before_the_upgrade, insertion):
    upgrade_to(before_the_upgrade, "head")

    with pytest.raises(IntegrityError, match="violates check constraint"), before_the_upgrade.begin() as connection:
        connection.execute(text(insertion), {"table": TABLE})
