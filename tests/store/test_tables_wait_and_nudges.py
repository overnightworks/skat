"""The wait start lives on the table and the nudges on its chairs, both in the store: a version's change stamps the
service's clock, a nudge is decided under the table's row lock and leaves the version and the receipts alone, and both
outlive a restart.
"""

from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import select

from skat.store.schema import chairs, receipts, tables
from skat.store.tables import PostgresTableTransactions
from skat.table.asking import ASK_AGAIN_AFTER, revision_of
from skat.table.awaiting import awaited_seats
from skat.table.nudging import NudgeRefusal, NudgeRequest
from skat.table.records import StandUp
from skat.table.rules import STAND_UP
from skat.table.series_end import AGREE_TO_END_SERIES, END_ANSWER_SECONDS, SeriesEndCommand
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.ended_tables import pause_due_in
from tests.support.seated_tables import (
    OPENER,
    SEATED,
    WAITING_SINCE,
    seated_table,
    table_held_by_mozart,
    undealt_table,
)
from tests.support.series_store import pass_the_hand_in
from tests.support.table_rows import (
    WorkInAThread,
    chair_columns,
    hold_due_in,
    table_value,
    wait_until_a_session_waits_for_a_lock,
)

pytestmark = pytest.mark.postgres

STEP_SECONDS = 5
EVERYONE = streaming(actor.account_id for actor in SEATED)


@pytest.fixture
def table_id(timed_service):
    return seated_table(timed_service, "wait")


def waiting_since_of(engine, table_id):
    return table_value(engine, tables.c.waiting_since, table_id.value)


def nudge_columns(engine, table_id):
    return chair_columns(engine, table_id.value, chairs.c.nudge_version, chairs.c.nudge_seats, chairs.c.nudged_at)


def receipt_count(engine):
    with engine.connect() as connection:
        return len(connection.execute(select(receipts.c.command)).all())


def nudgers_of_the_awaited_seat(service, table_id):
    """The seat the hand waits for and the seated actors who sit elsewhere and may nudge it."""
    own_seats = {
        actor: next(chair.seat for chair in service.view(actor, table_id.value, EVERYONE).chairs if chair.is_mine)
        for actor in SEATED
    }
    view = service.view(OPENER, table_id.value, EVERYONE)
    seat = min(awaited_seats(view))
    return seat, [actor for actor in SEATED if own_seats[actor] != seat]


def seat_the_table_waits_for(service, table_id):
    seat, nudgers = nudgers_of_the_awaited_seat(service, table_id)
    return seat, nudgers[0]


def prepared_tap(service, table_id, *, nudges=0, by=None):
    """A nudge of the awaited seat, as read now, that runs when called; `by` names another nudger."""
    seat, nudger = seat_the_table_waits_for(service, table_id)
    nudger = by or nudger
    version = service.view(nudger, table_id.value, EVERYONE).version
    return lambda: service.nudge(nudger, table_id.value, NudgeRequest(version, seat, nudges), EVERYONE)


def tap(service, table_id, *, nudges=0):
    return prepared_tap(service, table_id, nudges=nudges)()


class TestTheWaitStart:
    def test_a_table_starts_waiting_when_the_service_opens_it(self, engine, table_id):
        assert waiting_since_of(engine, table_id) == WAITING_SINCE

    def test_a_command_that_moves_the_version_stamps_the_clock_and_its_answer_carries_it(
        self, clock, timed_service, engine, table_id
    ):
        clock.append(WAITING_SINCE + timedelta(seconds=17))

        moved = timed_service.run(STAND_UP, OPENER, StandUp("stand-opener", table_id.value), EVERYONE)

        assert waiting_since_of(engine, table_id) == WAITING_SINCE + timedelta(seconds=17)
        assert moved.view.waiting_since == WAITING_SINCE + timedelta(seconds=17)

    def test_a_refused_command_and_a_replay_leave_the_start_as_it_is(self, clock, timed_service, engine, table_id):
        command = StandUp("stand-opener", table_id.value)
        timed_service.run(STAND_UP, OPENER, command, EVERYONE)
        stamped = waiting_since_of(engine, table_id)
        clock.append(WAITING_SINCE + timedelta(seconds=90))

        timed_service.run(STAND_UP, OPENER, command, EVERYONE)

        assert waiting_since_of(engine, table_id) == stamped

    def test_a_deal_after_the_pause_stamps_the_clock_of_the_deal(
        self, clock, timed_service, engine, transactions, stored, table_id
    ):
        pass_the_hand_in(timed_service, transactions, table_id.value)
        pause_due_in(engine, table_id, -1)
        clock.append(WAITING_SINCE + timedelta(seconds=40))

        assert timed_service.server_steps().deal_after_pause(table_id, lambda _seated: nullcontext(EVERYONE)) is True

        assert waiting_since_of(engine, table_id) == WAITING_SINCE + timedelta(seconds=40)

    def test_a_deal_at_once_stamps_the_clock_of_the_deal(
        self, clock, timed_service, engine, transactions, stored, table_id
    ):
        pass_the_hand_in(timed_service, transactions, table_id.value)
        clock.append(WAITING_SINCE + timedelta(seconds=31))

        assert timed_service.server_steps().deal_next(table_id, nullcontext(EVERYONE)) is True

        assert waiting_since_of(engine, table_id) == WAITING_SINCE + timedelta(seconds=31)

    def test_a_lapsed_end_answer_stamps_the_clock_of_the_lapse(
        self, clock, timed_service, engine, transactions, stored
    ):
        series = seated_table(timed_service, "series", series_length=3)
        pass_the_hand_in(timed_service, transactions, series.value)
        proposal = SeriesEndCommand("propose-end", series.value)
        assert timed_service.run(AGREE_TO_END_SERIES, OPENER, proposal, EVERYONE).refusal is None
        clock.append(WAITING_SINCE + timedelta(seconds=END_ANSWER_SECONDS + 7))

        timed_service.server_steps().lapse_end_answers(series)

        assert waiting_since_of(engine, series) == WAITING_SINCE + timedelta(seconds=END_ANSWER_SECONDS + 7)

    def test_a_freed_chair_stamps_the_clock_of_the_freeing(self, clock, timed_service, engine):
        undealt = undealt_table(timed_service, "freed")
        hold_due_in(engine, undealt, SEATED[1].account_id, -1)
        clock.append(WAITING_SINCE + timedelta(seconds=23))

        assert timed_service.server_steps().free_held_chair(undealt, SEATED[1].account_id, nullcontext(True)) is True

        assert waiting_since_of(engine, undealt) == WAITING_SINCE + timedelta(seconds=23)

    def test_a_version_move_stores_the_first_ask_of_the_new_version_while_an_agent_sits_there(
        self, clock, timed_service, engine
    ):
        table = table_held_by_mozart(timed_service)
        moved_at = WAITING_SINCE + timedelta(seconds=17)
        clock.append(moved_at)

        moved = timed_service.run(STAND_UP, OPENER, StandUp("stand-opener", table), EVERYONE)

        assert moved.refusal is None
        assert table_value(engine, tables.c.ask_due_at, table) == moved_at + timedelta(seconds=ASK_AGAIN_AFTER)

    def test_a_restart_reads_the_start_it_stored(self, engine, timed_service, table_id):
        restarted = PostgresTableTransactions(engine)

        with restarted.begin() as transaction:
            assert transaction.table(table_id).waiting_since == WAITING_SINCE


class TestTheNudges:
    def test_a_nudge_is_stored_on_the_nudged_chair_and_moves_no_version_and_stores_no_receipt(
        self, clock, timed_service, engine, transactions, stored, table_id
    ):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        version = stored(transactions, table_id.value).version
        receipts_before = receipt_count(engine)

        nudged = tap(timed_service, table_id)

        seat, _ = seat_the_table_waits_for(timed_service, table_id)
        assert nudged.refusal is None
        assert stored(transactions, table_id.value).version == version
        assert receipt_count(engine) == receipts_before
        assert nudge_columns(engine, table_id)[seat][0] == version
        assert nudge_columns(engine, table_id)[seat][2] == WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER)
        assert waiting_since_of(engine, table_id) == WAITING_SINCE

    def test_a_nudge_of_an_identifier_that_names_no_table_finds_no_table(self, timed_service, table_id):
        seat, nudger = seat_the_table_waits_for(timed_service, table_id)
        request = NudgeRequest(1, seat, 0)

        assert timed_service.nudge(nudger, "not-a-table", request, EVERYONE) is None

    def test_a_nudge_before_the_minute_is_refused_and_stores_nothing(self, clock, timed_service, engine, table_id):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER - 1))

        refused = tap(timed_service, table_id)

        assert refused.refusal is NudgeRefusal.TOO_EARLY
        assert set(nudge_columns(engine, table_id).values()) == {(None, None, None)}

    def test_the_nudges_survive_a_restart_and_the_second_waits_a_minute_from_the_stored_time(
        self, clock, timed_service, engine, table_id
    ):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        tap(timed_service, table_id)
        restarted = TableService(PostgresTableTransactions(engine), now=lambda: clock[-1])

        too_early = tap(restarted, table_id, nudges=1)
        clock.append(WAITING_SINCE + timedelta(seconds=2 * ASK_AGAIN_AFTER))
        second = tap(restarted, table_id, nudges=1)

        assert (too_early.refusal, second.refusal) == (NudgeRefusal.ALREADY_NUDGED, None)
        seat, _ = seat_the_table_waits_for(restarted, table_id)
        assert len(nudge_columns(engine, table_id)[seat][1]) == 2

    def test_the_same_tap_sent_again_with_the_count_it_saw_makes_no_second_nudge(
        self, clock, timed_service, engine, table_id
    ):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        tap(timed_service, table_id)
        stored_once = nudge_columns(engine, table_id)

        again = tap(timed_service, table_id)

        assert (again.refusal, again.made) == (None, False)
        assert nudge_columns(engine, table_id) == stored_once

    def test_a_move_of_the_version_keeps_the_stored_columns_and_the_chair_counts_none_of_them(
        self, clock, timed_service, engine, table_id
    ):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        tap(timed_service, table_id)
        stored_before = nudge_columns(engine, table_id)
        seat, _ = seat_the_table_waits_for(timed_service, table_id)

        moved = timed_service.run(STAND_UP, OPENER, StandUp("stand-opener", table_id.value), EVERYONE)

        assert nudge_columns(engine, table_id) == stored_before
        assert moved.view.chairs[seat - 1].nudges is None

    def test_the_heartbeats_record_tells_a_nudge_of_the_current_version_and_nothing_after_the_version_moved(
        self, clock, timed_service, transactions, table_id
    ):
        def nudge_times():
            with transactions.begin() as transaction:
                return transaction.versions_of([table_id])[0].nudge_times

        assert nudge_times() == ()
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        tap(timed_service, table_id)
        told = nudge_times()
        timed_service.run(STAND_UP, OPENER, StandUp("stand-opener", table_id.value), EVERYONE)

        assert (told, nudge_times()) == ((WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER),), ())

    def test_a_nudge_made_while_a_move_holds_the_table_waits_for_it_and_is_refused_as_of_an_older_version(
        self, clock, timed_service, engine, transactions, table_id
    ):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        racing = WorkInAThread(prepared_tap(timed_service, table_id))
        with transactions.begin() as moving:
            table = moving.locked_table(table_id)
            racing.start()
            wait_until_a_session_waits_for_a_lock(engine, racing)
            moving.save_table(replace(table, version=table.version + 1), played_at=None)
        racing.join(STEP_SECONDS)

        assert racing.outcome[0].refusal is NudgeRefusal.STALE_VERSION
        assert set(nudge_columns(engine, table_id).values()) == {(None, None, None)}

    def test_two_nudges_racing_for_one_seat_make_one_count(self, clock, timed_service, engine, transactions, table_id):
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER))
        seat, nudgers = nudgers_of_the_awaited_seat(timed_service, table_id)
        racers = [WorkInAThread(prepared_tap(timed_service, table_id, by=who)) for who in nudgers]
        with transactions.begin() as holding:
            holding.locked_table(table_id)
            for racer in racers:
                racer.start()
            wait_until_a_session_waits_for_a_lock(engine, racers[-1])
        for racer in racers:
            racer.join(STEP_SECONDS)

        made = [racer.outcome[0].made for racer in racers]
        assert sorted(made) == [False, True]
        assert len(nudge_columns(engine, table_id)[seat][1]) == 1


class TestTheAgentsRevision:
    def test_is_equal_for_two_services_on_one_store_and_moves_with_the_minute_and_a_nudge(
        self, clock, timed_service, engine, table_id
    ):
        other_pod = TableService(PostgresTableTransactions(engine), now=lambda: clock[-1])
        seat, nudgers = nudgers_of_the_awaited_seat(timed_service, table_id)
        awaited = next(actor for actor in SEATED if actor not in nudgers)

        def revisions():
            return [
                service.member_view(awaited.account_id, table_id.value, EVERYONE).revision
                for service in (timed_service, other_pod)
            ]

        version = timed_service.view(awaited, table_id.value, EVERYONE).version
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER / 2))
        at_half_a_minute = revisions()
        clock.append(WAITING_SINCE + timedelta(seconds=ASK_AGAIN_AFTER + ASK_AGAIN_AFTER / 2))
        after_a_minute = revisions()
        tap(other_pod, table_id)
        after_a_nudge = revisions()

        assert at_half_a_minute == [revision_of(version, 0)] * 2
        assert after_a_minute == [revision_of(version, 1)] * 2
        assert after_a_nudge == [revision_of(version, 2)] * 2
        assert seat == next(
            chair.seat for chair in timed_service.view(awaited, table_id.value, EVERYONE).chairs if chair.is_mine
        )
