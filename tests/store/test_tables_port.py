"""The store port's decisions, each held by the in-memory store the table tests stand on and by Postgres alike."""

import itertools
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from agents.calling import NO_BOOK_ENTRY
from sqlalchemy.exc import IntegrityError

from skat.engine.baguette import GAMES_IN_A_BAGUETTE
from skat.store.tables import PostgresTableTransactions
from skat.table.records import BaguetteOptions, Ending, EndReason, HandProgress, Receipt, Series, TableOptions
from skat.table.rules import CREATE_TABLE_COMMAND, EmptyWait
from skat.table.transactions import DuplicateReceiptError, HeldChair, TableTransactions
from tests.support.fake_tables import DealtWithoutTimeError, FakeTableStore, FreeChairReadyError
from tests.support.played_game import a_passed_in_hand, after_the_first_game, table_in
from tests.support.seated_tables import ANNA, BEN, CLEO, a_table, chairs_of, table_id_of
from tests.support.stored_game import ENDED_AT, ended_at, save

if TYPE_CHECKING:
    from skat.table.records import TableRecord

pytestmark = pytest.mark.integration

PLAYED_AT = datetime(2026, 11, 2, 12, tzinfo=UTC)
NOW = datetime(2026, 11, 20, 12, tzinfo=UTC)


@dataclass(frozen=True)
class Side:
    """One implementation of the port, with the error it raises for each constraint the port names."""

    transactions: TableTransactions
    free_chair_ready: type[Exception]
    dealt_without_time: type[Exception]


def a_fake_side(_request):
    # Each reading of the clock is later than the one before, as each Postgres transaction's time is.
    ticks = itertools.count()
    store = FakeTableStore(lambda: NOW + timedelta(microseconds=next(ticks)))
    return Side(store, FreeChairReadyError, DealtWithoutTimeError)


def a_postgres_side(request):
    transactions = PostgresTableTransactions(request.getfixturevalue("engine"))
    return Side(transactions, IntegrityError, IntegrityError)


@pytest.fixture(params=[pytest.param(a_fake_side, id="fake"), pytest.param(a_postgres_side, id="postgres")])
def side(request):
    return request.param(request)


@pytest.fixture
def transactions(side):
    return side.transactions


def opened(transactions, number=1, **fields) -> TableRecord:
    """A stored table with Anna, Ben and Cleo seated and no hand dealt."""
    record = a_table(table_id=table_id_of(number), **fields)
    with transactions.begin() as transaction:
        transaction.add_table(record, ANNA.display_name)
    return record


def a_dealt(record: TableRecord) -> TableRecord:
    return replace(record, dealer=1, hand=table_in(HandProgress()).hand)


def dealt(transactions, number=1, played_at=PLAYED_AT) -> TableRecord:
    record = a_dealt(opened(transactions, number))
    with transactions.begin() as transaction:
        transaction.save_table(record, played_at=played_at)
    return record


def with_a_booked_baguette(record: TableRecord) -> TableRecord:
    return replace(record, passed_in_hands=tuple(a_passed_in_hand() for _ in range(GAMES_IN_A_BAGUETTE)))


def read(transactions, record):
    with transactions.begin() as transaction:
        return transaction.table(record.id)


def left(transactions, record, person, seconds):
    with transactions.begin() as transaction:
        transaction.store_leave(record.id, person.account_id, seconds, newest_wins=True)


def holds_left(transactions, record):
    with transactions.begin() as transaction:
        return transaction.hold_seconds_left(record.id)


def due_holds(transactions, limit=10):
    with transactions.begin() as transaction:
        return transaction.due_holds(limit)


def paused(transactions, record, seconds, *, replace_pending=True):
    with transactions.begin() as transaction:
        transaction.store_next_deal(record.id, seconds, replace=replace_pending)


def due_next_deals(transactions, limit=10):
    with transactions.begin() as transaction:
        return transaction.due_next_deals(limit)


def asking(transactions, record, at):
    with transactions.begin() as transaction:
        transaction.store_ask_due(record.id, at)


def due_asks(transactions, limit=10):
    with transactions.begin() as transaction:
        return transaction.due_asks(NOW, limit)


def a_receipt(record, command_id, command="sit"):
    return Receipt(ANNA.account_id, command_id, command, "{}", record.id)


def receipted(transactions, receipt):
    with transactions.begin() as transaction:
        transaction.add_receipt(receipt)


def replayed(transactions, command_id):
    with transactions.begin() as transaction:
        return transaction.replay(ANNA.account_id, command_id)


def forgotten(transactions, cutoff):
    with transactions.begin() as transaction:
        return transaction.forget_ended_before(cutoff)


class TestChairHolds:
    def test_a_hold_has_the_seconds_left_rounded_up_and_a_due_one_none(self, transactions):
        record = opened(transactions)

        with transactions.begin() as transaction:
            for person, seconds in ((ANNA, 90.25), (BEN, 60), (CLEO, -5)):
                transaction.store_leave(record.id, person.account_id, seconds, newest_wins=True)
            seconds_left = transaction.hold_seconds_left(record.id)

        assert seconds_left == {ANNA.account_id: 91, BEN.account_id: 60, CLEO.account_id: 0}

    @pytest.mark.parametrize(
        ("newest_wins", "seconds_left"), [(True, 60), (False, 120)], ids=["newest-wins", "first-stays"]
    )
    def test_a_second_leave_replaces_the_hold_only_when_the_newest_wins(self, transactions, newest_wins, seconds_left):
        record = opened(transactions)

        with transactions.begin() as transaction:
            transaction.store_leave(record.id, ANNA.account_id, 120, newest_wins=True)
            transaction.store_leave(record.id, ANNA.account_id, 60, newest_wins=newest_wins)
            stored = transaction.hold_seconds_left(record.id)

        assert stored == {ANNA.account_id: seconds_left}

    @pytest.mark.parametrize(
        ("number", "account"),
        [(1, "account-nobody"), (2, ANNA.account_id)],
        ids=["no-chair-at-the-table", "no-such-table"],
    )
    def test_a_leave_without_a_chair_at_a_live_table_stores_nothing(self, transactions, number, account):
        opened(transactions)

        with transactions.begin() as transaction:
            transaction.store_leave(table_id_of(number), account, 60, newest_wins=True)
            stored = transaction.hold_seconds_left(table_id_of(number))

        assert stored == {}

    def test_a_deleted_hold_is_gone_and_never_due(self, transactions):
        record = opened(transactions)
        left(transactions, record, ANNA, -5)

        with transactions.begin() as transaction:
            transaction.delete_hold(record.id, ANNA.account_id)
            due = transaction.locked_hold_due(record.id, ANNA.account_id)

        assert (due, holds_left(transactions, record)) == (False, {})

    @pytest.mark.parametrize(("seconds", "is_due"), [(-5, True), (60, False)], ids=["past", "ahead"])
    def test_a_locked_hold_is_due_once_its_time_has_passed(self, transactions, seconds, is_due):
        record = opened(transactions)
        left(transactions, record, ANNA, seconds)

        with transactions.begin() as transaction:
            assert transaction.locked_hold_due(record.id, ANNA.account_id) is is_due

    def test_the_due_holds_come_earliest_first_up_to_the_limit(self, transactions):
        record = opened(transactions)
        left(transactions, record, ANNA, -10)
        left(transactions, record, BEN, -30)
        left(transactions, record, CLEO, -20)
        other = opened(transactions, 2)
        left(transactions, other, ANNA, 60)

        earliest = (HeldChair(record.id, BEN.account_id), HeldChair(record.id, CLEO.account_id))
        assert due_holds(transactions) == (*earliest, HeldChair(record.id, ANNA.account_id))
        assert due_holds(transactions, 2) == earliest


class TestNextDeals:
    @pytest.mark.parametrize(("seconds", "is_due"), [(-5, True), (60, False)], ids=["past", "ahead"])
    def test_a_pause_is_due_once_its_time_has_passed(self, transactions, seconds, is_due):
        record = dealt(transactions)

        paused(transactions, record, seconds)

        with transactions.begin() as transaction:
            assert transaction.locked_next_deal_due(record.id) is is_due

    @pytest.mark.parametrize(
        ("replace_pending", "is_due"), [(True, True), (False, False)], ids=["replaced", "first-stays"]
    )
    def test_a_second_pause_replaces_the_pending_one_only_when_asked_to(self, transactions, replace_pending, is_due):
        record = dealt(transactions)
        paused(transactions, record, 60)

        paused(transactions, record, -5, replace_pending=replace_pending)

        with transactions.begin() as transaction:
            assert transaction.locked_next_deal_due(record.id) is is_due

    @pytest.mark.parametrize("ends", [False, True], ids=["undealt", "ended"])
    def test_only_a_dealt_live_table_gets_a_pause(self, transactions, ends):
        record = dealt(transactions) if ends else opened(transactions)
        if ends:
            ended_at(transactions, record.id)

        paused(transactions, record, -5)

        assert due_next_deals(transactions) == ()

    def test_the_due_pauses_come_earliest_first_up_to_the_limit(self, transactions):
        first, second, third, ahead = (dealt(transactions, number) for number in (1, 2, 3, 4))
        for record, seconds in ((first, -10), (second, -30), (third, -20), (ahead, 60)):
            paused(transactions, record, seconds)

        assert due_next_deals(transactions) == (second.id, third.id, first.id)
        assert due_next_deals(transactions, 2) == (second.id, third.id)

    def test_a_deleted_pause_is_never_due(self, transactions):
        record = dealt(transactions)
        paused(transactions, record, -5)

        with transactions.begin() as transaction:
            transaction.delete_next_deal(record.id)
            due = transaction.locked_next_deal_due(record.id)

        assert (due, due_next_deals(transactions)) == (False, ())


class TestEmptyWait:
    def test_the_wait_is_unset_until_stamped_then_runs_until_up_and_clears(self, transactions):
        record = opened(transactions)
        with transactions.begin() as transaction:
            unset = transaction.empty_wait(record.id, 3600)
            transaction.stamp_empty_since(record.id)
        with transactions.begin() as transaction:
            running, up = transaction.empty_wait(record.id, 3600), transaction.empty_wait(record.id, 0)
            transaction.clear_empty_since(record.id)
            cleared = transaction.empty_wait(record.id, 0)

        assert (unset, running, up, cleared) == (EmptyWait.UNSET, EmptyWait.RUNNING, EmptyWait.UP, EmptyWait.UNSET)

    def test_the_due_empty_tables_are_the_undealt_ones_longest_waiting_first_up_to_the_limit(self, transactions):
        first, second, third = (opened(transactions, number) for number in (1, 2, 3))
        with_a_hand, over = dealt(transactions, 4), opened(transactions, 5)
        for record in (with_a_hand, over, third, first, second):
            with transactions.begin() as transaction:
                transaction.stamp_empty_since(record.id)
        ended_at(transactions, over.id)

        with transactions.begin() as transaction:
            assert transaction.due_empty_tables(0, 10) == (third.id, first.id, second.id)
            assert transaction.due_empty_tables(0, 2) == (third.id, first.id)
            assert transaction.due_empty_tables(3600, 10) == ()

    def test_the_unstamped_tables_are_the_live_undealt_ones_without_a_time_in_id_order(self, transactions):
        second, first, stamped, over = (opened(transactions, number) for number in (2, 1, 3, 4))
        dealt(transactions, 5)
        ended_at(transactions, over.id)
        with transactions.begin() as transaction:
            transaction.stamp_empty_since(stamped.id)

        with transactions.begin() as transaction:
            assert transaction.unstamped_tables() == (first.id, second.id)


class TestDueAsks:
    def test_the_due_asks_come_earliest_first_up_to_the_limit(self, transactions):
        first, second, third, ahead, none = (opened(transactions, number) for number in (1, 2, 3, 4, 5))
        for record, seconds in ((first, -10), (second, -30), (third, -20), (ahead, 60), (none, -40)):
            asking(transactions, record, NOW + timedelta(seconds=seconds))
        asking(transactions, none, None)

        assert due_asks(transactions) == (second.id, third.id, first.id)
        assert due_asks(transactions, 2) == (second.id, third.id)

    @pytest.mark.parametrize("claimed_after", [False, True], ids=["claimed-before-the-end", "claimed-after-it"])
    def test_an_ended_table_keeps_its_due_claim_until_it_is_cleared(self, transactions, claimed_after):
        record = opened(transactions)
        if not claimed_after:
            asking(transactions, record, NOW)
        ended_at(transactions, record.id)
        if claimed_after:
            asking(transactions, record, NOW)

        listed = due_asks(transactions)
        asking(transactions, record, None)

        assert (listed, due_asks(transactions)) == ((record.id,), ())


class TestConstraints:
    def test_a_free_chair_that_is_ready_is_refused(self, side):
        record = opened(side.transactions)
        ready_and_free = replace(record, chairs=chairs_of((1, ANNA), (2, BEN), ready_seats=(3,)))

        with pytest.raises(side.free_chair_ready):
            save(side.transactions, ready_and_free)

        assert read(side.transactions, record).chairs == record.chairs

    def test_a_dealt_table_without_a_last_played_time_is_refused(self, side):
        record = opened(side.transactions)
        undated = a_dealt(record)

        with pytest.raises(side.dealt_without_time):
            save(side.transactions, undated)

        assert read(side.transactions, record).dealer is None


class TestReceiptsAndRollback:
    def test_a_second_receipt_under_one_command_id_is_refused_and_the_first_stays(self, transactions):
        record = opened(transactions)
        receipted(transactions, a_receipt(record, "one"))
        second = a_receipt(record, "one", command="stand")

        with pytest.raises(DuplicateReceiptError):
            receipted(transactions, second)

        assert replayed(transactions, "one").command == "sit"

    def test_a_block_that_raises_leaves_the_store_as_it_found_it(self, transactions):
        record, other = dealt(transactions), dealt(transactions, 3)

        class AbandonedError(Exception):
            pass

        def abandon():
            with transactions.begin() as transaction:
                transaction.add_receipt(a_receipt(record, "one"))
                transaction.store_leave(record.id, ANNA.account_id, -5, newest_wins=True)
                transaction.store_next_deal(record.id, -5, replace=True)
                transaction.store_ask_due(record.id, NOW)
                transaction.stamp_empty_since(record.id)
                transaction.save_book_entry(record.id, "account-mozart", NO_BOOK_ENTRY)
                transaction.add_table(a_table(table_id=table_id_of(2)), ANNA.display_name)
                transaction.save_table(after_the_first_game(other), played_at=None)
                transaction.store_ask_due(other.id, NOW)
                transaction.end_table(other.id, ENDED_AT, Ending(EndReason.CLOSED))
                raise AbandonedError

        with pytest.raises(AbandonedError):
            abandon()

        assert replayed(transactions, "one") is None
        assert (due_holds(transactions), due_next_deals(transactions), due_asks(transactions)) == ((), (), ())
        with transactions.begin() as transaction:
            assert transaction.table(table_id_of(2)) is None
            assert transaction.empty_wait(record.id, 0) is EmptyWait.UNSET
            assert transaction.book_accounts_at(record.id) == frozenset()
            facts = transaction.paused_facts(other.id)
            assert (facts.last_played_at, facts.opener_name) == (PLAYED_AT, ANNA.display_name)
        assert forgotten(transactions, ENDED_AT) == 0
        ended_at(transactions, other.id)
        assert read(transactions, other).last_series is None
        assert forgotten(transactions, ENDED_AT) == 1


class TestEndingATable:
    def test_an_ended_table_is_a_version_on_and_keeps_only_its_create_receipt(self, transactions):
        record = dealt(transactions)
        receipted(transactions, a_receipt(record, "create", command=CREATE_TABLE_COMMAND))
        receipted(transactions, a_receipt(record, "sit"))

        ended_at(transactions, record.id, Ending.unplayed(30))

        ended = read(transactions, record)
        assert (ended.version, ended.ending, ended.last_series) == (record.version + 1, Ending.unplayed(30), None)
        assert replayed(transactions, "create").table == ended
        assert replayed(transactions, "sit") is None
        with transactions.begin() as transaction:
            assert transaction.locked_table(record.id) is None
            facts = transaction.paused_facts(record.id)
            assert (facts.last_played_at, facts.opener_name) == (None, None)
            assert transaction.played_before(PLAYED_AT) == ()

    def test_the_end_drops_the_holds_the_pause_and_the_book_rows(self, transactions):
        record = dealt(transactions)
        left(transactions, record, ANNA, -5)
        paused(transactions, record, -5)
        with transactions.begin() as transaction:
            transaction.save_book_entry(record.id, "account-mozart", NO_BOOK_ENTRY)

        ended_at(transactions, record.id)

        assert (holds_left(transactions, record), due_holds(transactions)) == ({}, ())
        assert due_next_deals(transactions) == ()
        with transactions.begin() as transaction:
            assert transaction.book_accounts_at(record.id) == frozenset()

    @pytest.mark.parametrize("booked", [False, True], ids=["finished-game", "booked-baguette"])
    def test_an_end_in_a_series_with_nothing_recorded_keeps_the_last_one_that_has(self, transactions, booked):
        options = TableOptions(baguette=BaguetteOptions()) if booked else TableOptions()
        record = opened(transactions, options=options, series=Series(12, 1))
        recorded = with_a_booked_baguette(record) if booked else after_the_first_game(record)
        save(transactions, recorded)
        save(transactions, replace(recorded, series=Series(12, 0, number=2), game_list=(), passed_in_hands=()))

        ended_at(transactions, record.id)

        last = read(transactions, record).last_series
        assert (last.number, len(last.game_list), len(last.passed_in_hands)) == (
            1,
            int(not booked),
            GAMES_IN_A_BAGUETTE if booked else 0,
        )


class TestForgetting:
    @pytest.mark.parametrize(
        ("finished_in_series", "booked"),
        [(None, False), (None, True), (1, False), (2, False)],
        ids=["no-game", "only-a-booked-baguette", "an-earlier-series", "the-last-series"],
    )
    def test_only_an_ended_table_with_a_game_in_some_series_stays_and_loses_the_closers_name(
        self, transactions, finished_in_series, booked
    ):
        options = TableOptions(baguette=BaguetteOptions()) if booked else TableOptions()
        record = opened(transactions, options=options, series=Series(12, 1))
        if booked:
            save(transactions, with_a_booked_baguette(record))
        if finished_in_series is not None:
            listed = after_the_first_game(replace(record, series=Series(12, 1, number=finished_in_series)))
            save(transactions, listed)
            if finished_in_series == 1:
                save(transactions, replace(listed, series=Series(12, 0, number=2), game_list=()))
        receipted(transactions, a_receipt(record, "create", command=CREATE_TABLE_COMMAND))
        ended_at(transactions, record.id, Ending(EndReason.CLOSED, closed_by_name="Anna"))

        deleted = forgotten(transactions, ENDED_AT)

        stays = finished_in_series is not None
        kept = read(transactions, record)
        assert (deleted, kept is not None, replayed(transactions, "create") is not None) == (
            int(not stays),
            stays,
            stays,
        )
        assert kept is None or kept.ending == Ending(EndReason.CLOSED)

    def test_a_table_that_ended_after_the_cutoff_keeps_everything(self, transactions):
        record = opened(transactions)
        ending = Ending(EndReason.CLOSED, closed_by_name="Anna")
        ended_at(transactions, record.id, ending)

        deleted = forgotten(transactions, ENDED_AT - timedelta(seconds=1))

        assert (deleted, read(transactions, record).ending) == (0, ending)

    def test_a_forgotten_table_leaves_no_hold_pause_or_claim(self, transactions):
        record = dealt(transactions)
        left(transactions, record, ANNA, -5)
        paused(transactions, record, -5)
        asking(transactions, record, NOW)
        ended_at(transactions, record.id)

        forgotten(transactions, ENDED_AT)

        assert (due_holds(transactions), due_next_deals(transactions), due_asks(transactions)) == ((), (), ())
