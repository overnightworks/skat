"""The invitation book against Postgres: the accept's one-chair race, the book across a restart and the retention."""

import random
import threading
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from agents.calling import ControlOutcome, OfferState
from agents.member import INVITATION_SECONDS, AcceptInvitationRefusal, StandingState
from sqlalchemy import text

from skat.store.migrate import create_store_engine
from skat.store.tables import PostgresTableTransactions
from skat.table.member_place import ENDED_CALL_KEPT, Acceptance, CallOffer, EndedRow
from skat.table.records import (
    Actor,
    CreateTable,
    Ending,
    EndReason,
    HandProgress,
    Occupant,
    OccupantKind,
    SitDown,
    StandUp,
    TableId,
)
from skat.table.rules import STAND_UP
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.calls import call_facts, viewer_of
from tests.support.faulty_tables import HANG_DEADLINE_SECONDS, WAIT_DEADLINE_SECONDS, BothReadBeforeEitherWrites
from tests.support.played_game import table_in
from tests.support.postgres import created_database
from tests.support.seeded_people import store_record
from tests.support.table_rows import (
    POSTGRES_EMPTY_SECONDS,
    WorkInAThread,
    lapse_the_empty_wait,
    statements_of,
)

pytestmark = pytest.mark.integration

OPENER = Actor(account_id="account-opener", display_name="Anna")
VISITOR = Actor(account_id="account-visitor", display_name="Ben")
MOZART = Actor(account_id="account-mozart", display_name="Mozart", kind=OccupantKind.AGENT)
BACH = Actor(account_id="account-bach", display_name="Bach", kind=OccupantKind.AGENT)
HAYDN = Actor(account_id="account-haydn", display_name="Haydn", kind=OccupantKind.AGENT)
START = datetime(2026, 11, 1, 12, tzinfo=UTC)
LASTING = timedelta(seconds=INVITATION_SECONDS)
LATER = START + LASTING
OWNER_AT_THE_TABLE = frozenset({OPENER.account_id})


@pytest.fixture
def service(transactions):
    return TableService(transactions, random_source=random.Random(8), now=lambda: START)  # noqa: S311 - seeded


@pytest.fixture
def table_id(service):
    table_id = service.create(OPENER, CreateTable(command_id="command-open")).id
    service.sit(VISITOR, SitDown("command-ben", table_id, 2), streaming())
    return table_id


def invite(service, table_id, agent):
    facts = call_facts(agent.account_id, OPENER.account_id)
    return service.invite_agent(TableId(table_id), facts, streaming())


def book_row(engine, agent):
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT epoch, invitation_id, owner_account, inviter_account, ended_outcome FROM member_book"
                " WHERE agent_account = :a"
            ),
            {"a": agent.account_id},
        ).one()


def accept(service, table_id, agent, offer):
    return service.accept_invitation(
        agent, OPENER.account_id, Acceptance(table_id, offer.id, offer.epoch), streaming(OWNER_AT_THE_TABLE)
    )


class TestTwoAcceptsForTheLastChair:
    def test_seat_exactly_one_and_refuse_the_other_busy(self, service, engine, table_id):
        offers = {agent: invite(service, table_id, agent) for agent in (MOZART, BACH)}
        racing = TableService(BothReadBeforeEitherWrites(PostgresTableTransactions(engine), 2), now=lambda: START)
        results = {}

        def run(agent):
            results[agent.display_name] = accept(racing, table_id, agent, offers[agent])

        threads = [threading.Thread(target=run, args=(agent,)) for agent in offers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        winners = [agent for agent in offers if results[agent.display_name].refusal is None]
        losers = [agent for agent in offers if results[agent.display_name].refusal is not None]
        assert [results[agent.display_name].refusal for agent in losers] == [AcceptInvitationRefusal.BUSY]
        assert len(winners) == 1
        chairs = service.view(OPENER, table_id, streaming()).chairs
        assert [chair.occupant_name for chair in chairs] == ["Anna", "Ben", winners[0].display_name]
        assert [
            standing.state
            for standing in service.standings_of(winners[0].account_id, serves_view=False, streaming=None)
        ] == [StandingState.ACTIVE]
        assert service.standings_of(losers[0].account_id, serves_view=False, streaming=None) == ()


class TestTheBookAcrossARestart:
    def test_keeps_an_open_invitation_a_held_chair_and_the_epoch(self, service, engine, transactions, table_id):
        offer = invite(service, table_id, MOZART)
        service.sit(BACH, SitDown("command-bach", table_id, 3), streaming())
        with engine.begin() as connection:
            connection.execute(text("UPDATE member_book SET epoch = 4 WHERE agent_account = 'account-mozart'"))

        restarted = TableService(transactions, now=lambda: START)

        shown = restarted.standings_of(MOZART.account_id, serves_view=False, streaming=None)
        assert [(standing.state, standing.invitation.id, standing.invitation.epoch) for standing in shown] == [
            (StandingState.INVITED, offer.id, 4)
        ]
        assert [
            standing.state for standing in restarted.standings_of(BACH.account_id, serves_view=False, streaming=None)
        ] == [StandingState.ACTIVE]


def mozart_seated_by_an_accept(service, table_id):
    """Mozart in a chair it took by accepting its call, so the book keeps its row."""
    offer = invite(service, table_id, MOZART)
    assert accept(service, table_id, MOZART, offer).refusal is None


def states_of_mozart(service):
    return [each.state for each in service.standings_of(MOZART.account_id, serves_view=False, streaming=None)]


class TestAStandingTakesNoTableLock:
    def test_it_finishes_while_another_transaction_holds_the_tables_row_and_then_takes_the_agents_book_row(
        self, service, database_url, table_id
    ):
        mozart_seated_by_an_accept(service, table_id)
        holder = create_store_engine(database_url)
        try:
            with PostgresTableTransactions(holder).begin() as transaction:
                transaction.locked_table(TableId(table_id))
                reader = WorkInAThread(lambda: states_of_mozart(service))
                reader.start()
                reader.join(WAIT_DEADLINE_SECONDS)
                answered_while_held = not reader.is_alive()
                transaction.locked_book_entry(TableId(table_id), MOZART.account_id)
            reader.join(HANG_DEADLINE_SECONDS)
        finally:
            holder.dispose()

        assert (answered_while_held, reader.outcome) == (True, [[StandingState.ACTIVE]])

    @pytest.mark.parametrize(
        ("others", "change", "undisturbed"),
        [
            pytest.param((), "end", StandingState.PAUSED, id="the table ends"),
            pytest.param((BACH, HAYDN), "stand up", StandingState.ACTIVE, id="the agent stands up"),
        ],
    )
    def test_a_change_after_any_statement_of_the_read_is_one_standing_or_none(
        self, postgres_template, others, change, undisturbed
    ):
        def read(number):
            return self.a_standing_read_while_the_table_changes_after(postgres_template, number, others, change)

        statements, untouched = read(None)
        answers = [read(number)[1] for number in range(1, statements + 1)]

        assert untouched == [undisturbed]
        assert all(states in ([], [undisturbed]) for states in answers)
        assert answers[1] == []  # the second statement lists the agent's tables

    @staticmethod
    def a_standing_read_while_the_table_changes_after(template, number, others, change):
        """Mozart sits at a dealt table where nobody streams, with `others` in the chairs after its own and people in
        the rest; the change comes after the statement. Mozart sat down without a call, so the read holds no book row.
        """
        record = table_in(HandProgress())
        agents = tuple(
            replace(chair, occupant=Occupant(agent.account_id, agent.display_name, agent.kind, OPENER.account_id))
            for chair, agent in zip(record.chairs, (MOZART, *others), strict=False)
        )
        record = replace(record, chairs=(*agents, *record.chairs[len(agents) :]))
        with created_database(template) as url:
            engine, writer = create_store_engine(url), create_store_engine(url)
            service = TableService(PostgresTableTransactions(engine), now=lambda: START)
            with PostgresTableTransactions(writer).begin() as transaction:
                store_record(transaction, record, played_at=START)

            def end_the_table():
                with PostgresTableTransactions(writer).begin() as transaction:
                    transaction.locked_table(record.id)
                    transaction.end_table(record.id, START, Ending(EndReason.CLOSED))

            def stand_up():
                leaving = TableService(PostgresTableTransactions(writer), now=lambda: START)
                leaving.run(STAND_UP, MOZART, StandUp("command-stand", record.id.value), streaming())

            def change_after(sent):
                if sent == number:
                    changed = WorkInAThread({"end": end_the_table, "stand up": stand_up}[change])
                    changed.start()
                    changed.join(WAIT_DEADLINE_SECONDS)
                    assert not changed.is_alive()

            def states():
                standings = service.standings_of(MOZART.account_id, serves_view=False, streaming={})
                return [each.state for each in standings]

            try:
                return statements_of(engine, states, change_after)
            finally:
                engine.dispose()
                writer.dispose()


class TestRetention:
    def test_an_accept_ends_the_invitation_and_keeps_the_row_with_its_epoch_and_no_person(
        self, service, engine, table_id
    ):
        offer = invite(service, table_id, MOZART)

        assert accept(service, table_id, MOZART, offer).refusal is None

        assert tuple(book_row(engine, MOZART)) == (0, None, None, None, None)

    def test_a_refusal_that_ends_the_invitation_keeps_the_caller_and_the_outcome_alone_while_it_is_told(
        self, service, engine, table_id
    ):
        offer = invite(service, table_id, MOZART)

        result = service.accept_invitation(
            MOZART, OPENER.account_id, Acceptance(table_id, offer.id, offer.epoch), streaming()
        )

        assert result.refusal is AcceptInvitationRefusal.SPONSOR_AWAY
        row = book_row(engine, MOZART)
        assert (row.invitation_id, row.owner_account, row.inviter_account, row.ended_outcome) == (
            None,
            None,
            OPENER.account_id,
            ControlOutcome.OWNER_ABSENT.value,
        )

    def test_a_refusal_that_ends_the_invitation_tells_its_caller_how_it_ended_from_the_stored_row(
        self, service, table_id
    ):
        offer = invite(service, table_id, MOZART)
        service.accept_invitation(MOZART, OPENER.account_id, Acceptance(table_id, offer.id, offer.epoch), streaming())
        calls = [call_facts(MOZART.account_id, OPENER.account_id)]

        shown = service.offers_at(TableId(table_id), calls, streaming(), **viewer_of(calls[0])).listed[0]

        assert shown.row == EndedRow(ControlOutcome.OWNER_ABSENT, calls_again=True)

    def test_a_read_after_the_outcome_was_kept_forgets_the_invitation_and_its_two_people(
        self, service, engine, transactions, table_id
    ):
        invite(service, table_id, MOZART)
        later = TableService(transactions, now=lambda: LATER + ENDED_CALL_KEPT)

        assert later.standings_of(MOZART.account_id, serves_view=False, streaming=None) == ()

        assert tuple(book_row(engine, MOZART)) == (0, None, None, None, None)

    def test_a_read_while_the_outcome_is_kept_forgets_nothing(self, service, engine, transactions, table_id):
        invite(service, table_id, MOZART)
        later = TableService(transactions, now=lambda: LATER + timedelta(seconds=1))

        assert later.standings_of(MOZART.account_id, serves_view=False, streaming=None) == ()

        assert book_row(engine, MOZART).inviter_account == OPENER.account_id

    def test_a_new_invitation_replaces_the_people_of_an_expired_one(self, service, engine, transactions, table_id):
        invite(service, table_id, MOZART)
        later = TableService(transactions, now=lambda: LATER + ENDED_CALL_KEPT)
        facts = call_facts("account-mozart", "account-new-owner", "account-new-inviter")

        later.invite_agent(TableId(table_id), facts, streaming())

        assert book_row(engine, MOZART).owner_account == "account-new-owner"

    def test_the_end_of_the_table_removes_every_row_of_it(self, service, engine, table_id):
        invite(service, table_id, MOZART)
        invite(service, table_id, BACH)

        lapse_the_empty_wait(engine, table_id)
        assert (
            service.server_steps().end_empty_table(TableId(table_id), nullcontext(streaming()), POSTGRES_EMPTY_SECONDS)
            is True
        )

        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM member_book")).scalar_one() == 0


class TestRowsWrittenBeforeCoreDecidedCalling:
    """Rows in the book's layout, as earlier code wrote them, read and decide the same without a migration."""

    SOON_AFTER = START + timedelta(seconds=10)

    @staticmethod
    def write_row(engine, table_id, agent, *, expires_at, ended_outcome=None):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO member_book (table_id, agent_account, epoch, invitation_id, invitation_expires_at,"
                    " owner_account, inviter_account, ended_outcome)"
                    " VALUES (:t, :a, 2, 'invitation-written-before', :e, :o, :o, :ended)"
                ),
                {"t": table_id, "a": agent.account_id, "e": expires_at, "o": OPENER.account_id, "ended": ended_outcome},
            )

    @staticmethod
    def offer_of(service, table_id, agent):
        calls = [call_facts(agent.account_id, OPENER.account_id)]
        offers = service.offers_at(TableId(table_id), calls, streaming(), **viewer_of(calls[0]))
        return offers.listed[0]

    def test_an_open_invitation_stands_and_is_accepted(self, service, engine, table_id):
        self.write_row(engine, table_id, MOZART, expires_at=LATER)

        shown = service.standings_of(MOZART.account_id, serves_view=False, streaming=None)
        result = service.accept_invitation(
            MOZART,
            OPENER.account_id,
            Acceptance(table_id, "invitation-written-before", 2),
            streaming(OWNER_AT_THE_TABLE),
        )

        assert [(standing.state, standing.invitation.id) for standing in shown] == [
            (StandingState.INVITED, "invitation-written-before")
        ]
        assert result.refusal is None

    @pytest.mark.parametrize(
        ("ended_outcome", "outcome"),
        [
            pytest.param(None, ControlOutcome.NO_ANSWER, id="an-invitation-that-ran-out-is-no-answer"),
            pytest.param(ControlOutcome.BUSY, ControlOutcome.BUSY, id="a-busy-accept-stays-busy"),
            pytest.param(
                ControlOutcome.OWNER_ABSENT, ControlOutcome.OWNER_ABSENT, id="an-owner-away-accept-stays-away"
            ),
        ],
    )
    def test_an_ended_call_tells_its_caller_how_it_ended_while_it_is_kept(
        self, engine, transactions, table_id, ended_outcome, outcome
    ):
        self.write_row(
            engine,
            table_id,
            MOZART,
            expires_at=START,
            ended_outcome=None if ended_outcome is None else ended_outcome.value,
        )
        later = TableService(transactions, now=lambda: self.SOON_AFTER)

        assert self.offer_of(later, table_id, MOZART) == CallOffer(
            OfferState.AVAILABLE, row=EndedRow(outcome, calls_again=True)
        )

    def test_a_later_accept_of_an_invitation_that_ran_out_is_stale(self, engine, transactions, table_id):
        self.write_row(engine, table_id, MOZART, expires_at=START)
        later = TableService(transactions, now=lambda: self.SOON_AFTER)

        result = later.accept_invitation(
            MOZART,
            OPENER.account_id,
            Acceptance(table_id, "invitation-written-before", 2),
            streaming(OWNER_AT_THE_TABLE),
        )

        assert result.refusal is AcceptInvitationRefusal.STALE_INVITATION
