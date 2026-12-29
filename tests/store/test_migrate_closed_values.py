from datetime import UTC, datetime

import pytest
from agents.calling import ControlOutcome, control_outcome
from agents.turn import StopOutcome
from sqlalchemy import insert, text, update
from sqlalchemy.exc import IntegrityError

from skat.engine.deal import Position
from skat.store.hand_log import hands
from skat.store.migrate import migrate
from skat.store.schema import chairs, member_book, series, tables
from skat.store.tables import PostgresTableTransactions
from skat.table.records import GiveUpAsked, TableId
from tests.support.migrations import applied_revisions, held_at, run_in_transaction, served_revisions, upgrade_to

pytestmark = pytest.mark.integration

FIRST, SECOND = "0" * 32, "1" * 32
VERSION = 7
AT = datetime(2026, 12, 24, 18, 0, tzinfo=UTC)


def chair_row(table_id, seat, *, stopped=None, thinking=None, nudge_seats=None):
    account = f"account-{seat}"
    stated = stopped is not None or thinking is not None
    nudged = nudge_seats is not None
    return {
        "table_id": table_id,
        "seat": seat,
        "account_id": account,
        "display_name": f"Agent {seat}",
        "occupant_kind": "agent",
        "turn_state_account": account if stated else None,
        "turn_state_stopped": stopped,
        "turn_state_thinking": thinking,
        "turn_state_at": AT if stated else None,
        "nudge_version": VERSION if nudged else None,
        "nudge_seats": nudge_seats,
        "nudged_at": AT if nudged else None,
    }


def book_row(outcome, *, invited):
    """A call that ended with `outcome`, with or without the invitation's id and owner."""
    return {
        "table_id": FIRST,
        "agent_account": f"account-{outcome}-{'invited' if invited else 'bare'}",
        "invitation_id": "invitation" if invited else None,
        "invitation_expires_at": AT,
        "owner_account": "account-owner" if invited else None,
        "inviter_account": "account-inviter",
        "ended_outcome": outcome.value,
    }


def chair_rows():
    """Every stop outcome and a chair with none, each with no nudge, and a chair nudged twice."""
    first, second, third, fourth = (outcome.value for outcome in StopOutcome)
    return [
        chair_row(FIRST, 1, stopped=first, thinking=False),
        chair_row(FIRST, 2, stopped=second, thinking=False),
        chair_row(FIRST, 3, stopped=third, thinking=False),
        chair_row(SECOND, 1, stopped=fourth, thinking=False),
        chair_row(SECOND, 2, thinking=True),
        chair_row(SECOND, 3, nudge_seats=[1, 2]),
    ]


def book_rows():
    return [book_row(outcome, invited=invited) for outcome in ControlOutcome for invited in (True, False)]


@pytest.fixture
def before_the_upgrade(unmigrated_engine):
    """A database at 0078 holding what the releases before wrote into the columns the upgrade closes."""
    return held_at(
        unmigrated_engine,
        "0078",
        insert(tables).values([{"id": FIRST, "version": VERSION}, {"id": SECOND, "version": VERSION}]),
        insert(series).values([{"table_id": FIRST, "number": 1}, {"table_id": SECOND, "number": 1}]),
        insert(chairs).values(chair_rows()),
        insert(hands).values(table_id=FIRST, give_up_asked_by="forehand", give_up_offer=True),
        insert(member_book).values(book_rows()),
    )


def stored_rows(engine):
    with engine.connect() as connection:
        return [
            connection.execute(text(statement)).all()
            for statement in (
                "SELECT * FROM chairs ORDER BY table_id, seat",
                "SELECT * FROM hands",
                "SELECT * FROM member_book ORDER BY agent_account",
            )
        ]


def read_by_the_store(engine):
    with PostgresTableTransactions(engine).begin() as transaction:
        return [
            (transaction.table(TableId(each)), transaction.locked_book_entries_at(TableId(each)))
            for each in (FIRST, SECOND)
        ]


def test_the_rows_the_releases_before_wrote_stay_and_read_the_same(before_the_upgrade):
    before = stored_rows(before_the_upgrade)

    upgrade_to(before_the_upgrade, "0079")

    assert stored_rows(before_the_upgrade) == before

    upgrade_to(before_the_upgrade, "head")
    read = read_by_the_store(before_the_upgrade)

    assert [
        (chair.turn_state and chair.turn_state.stopped, chair.nudges and list(chair.nudges.nudgers))
        for table, _ in read
        for chair in table.chairs
    ] == [(row["turn_state_stopped"], row["nudge_seats"]) for row in chair_rows()]
    assert read[0][0].progress.give_up == GiveUpAsked(Position.FOREHAND, offer=True)
    assert {
        (agent_account, control_outcome(entry.ended_call.outcome).value)
        for _, book in read
        for agent_account, entry in book.items()
    } == {(row["agent_account"], row["ended_outcome"]) for row in book_rows()}


def one_chair(**changed):
    return update(chairs).where(chairs.c.table_id == FIRST, chairs.c.seat == 1).values(changed)


def nudged(seats):
    return one_chair(nudge_version=VERSION, nudge_seats=seats, nudged_at=AT)


@pytest.mark.parametrize(
    ("statement", "refused_by"),
    [
        pytest.param(
            one_chair(turn_state_stopped="quota"),
            "chairs_turn_state_stopped_is_a_stop_outcome",
            id="a-stop-with-another-word",
        ),
        pytest.param(
            update(member_book).values(ended_outcome="answered"),
            "member_book_ended_outcome_is_an_outcome",
            id="an-ended-call-with-another-word",
        ),
        pytest.param(
            one_chair(nudge_version=VERSION), "chairs_nudges_are_all_or_nothing", id="nudges-with-a-version-alone"
        ),
        pytest.param(
            one_chair(nudge_seats=[2], nudged_at=AT), "chairs_nudges_are_all_or_nothing", id="nudges-without-a-version"
        ),
        pytest.param(
            one_chair(nudge_version=VERSION, nudge_seats=[2]),
            "chairs_nudges_are_all_or_nothing",
            id="nudges-without-a-time",
        ),
        pytest.param(nudged([]), "chairs_nudge_seats_are_other_seats", id="no-nudger"),
        pytest.param(nudged([4]), "chairs_nudge_seats_are_other_seats", id="a-fourth-seat"),
        pytest.param(nudged([2, None]), "chairs_nudge_seats_are_other_seats", id="a-null-seat"),
        pytest.param(nudged([2, 1]), "chairs_nudge_seats_are_other_seats", id="the-chairs-own-seat"),
        pytest.param(
            update(hands).values(give_up_asked_by=None),
            "hands_an_offer_is_asked_of_the_declarer_alone",
            id="an-offer-without-an-ask",
        ),
        pytest.param(
            update(hands).values(give_up_claim="schneider"),
            "hands_an_offer_is_asked_of_the_declarer_alone",
            id="an-offer-with-a-claim",
        ),
        pytest.param(
            update(hands).values(give_up_declined_by="middlehand"),
            "hands_an_offer_is_asked_of_the_declarer_alone",
            id="an-offer-with-a-no",
        ),
        pytest.param(
            update(hands).values(give_up_agreed_by="middlehand"),
            "hands_an_offer_is_asked_of_the_declarer_alone",
            id="an-offer-with-a-yes",
        ),
        pytest.param(
            update(hands).values(give_up_open=True),
            "hands_an_offer_is_asked_of_the_declarer_alone",
            id="an-offer-with-an-open-play",
        ),
    ],
)
def test_the_store_refuses_a_row_that_breaks_a_rule(before_the_upgrade, statement, refused_by):
    upgrade_to(before_the_upgrade, "head")

    with pytest.raises(IntegrityError, match=refused_by):
        run_in_transaction(before_the_upgrade, statement)


def test_a_row_that_breaks_a_rule_stops_the_migration_and_nothing_else(before_the_upgrade):
    run_in_transaction(before_the_upgrade, one_chair(turn_state_stopped="quota"))

    with pytest.raises(IntegrityError, match="chairs_turn_state_stopped_is_a_stop_outcome"):
        migrate(before_the_upgrade)

    assert (applied_revisions(before_the_upgrade), served_revisions(before_the_upgrade)) == ({"0078"}, {"0078"})
