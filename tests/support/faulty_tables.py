import threading
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from datetime import datetime

    from agents.calling import BookEntry

    from skat.table.game_cards import GameCards
    from skat.table.records import EndedTable, Ending, Receipt, Replay, TableId, TableRecord
    from skat.table.rules import EmptyWait
    from skat.table.transactions import (
        HeldChair,
        LiveAsk,
        PausedFacts,
        TableTransaction,
        TableTransactions,
    )


BARRIER_TIMEOUT_SECONDS = 0.5
WAIT_DEADLINE_SECONDS = 10
HANG_DEADLINE_SECONDS = 120


class FaultyTableTransactions:
    """A transaction port that delegates to a real one and injects one fault through the port itself.

    `blind_first_replay` makes the first replay lookup find nothing, as when a rival request has not
    committed yet; `receipt_failure` is raised when a receipt is added;
    `save_failure` is raised after a table is saved; `end_failure` is raised after a table is ended.
    """

    def __init__(
        self,
        inner: TableTransactions,
        *,
        blind_first_replay: bool = False,
        receipt_failure: Exception | None = None,
        save_failure: Exception | None = None,
        end_failure: Exception | None = None,
    ) -> None:
        self._inner = inner
        self._blind_replays_left = 1 if blind_first_replay else 0
        self._receipt_failure = receipt_failure
        self._save_failure = save_failure
        self._end_failure = end_failure

    @contextmanager
    def begin(self) -> Iterator[_FaultyTransaction]:
        with self._inner.begin() as transaction:
            yield _FaultyTransaction(transaction, self)

    def take_blind_replay(self) -> bool:
        blind = self._blind_replays_left > 0
        self._blind_replays_left -= blind
        return blind

    @property
    def save_failure(self) -> Exception | None:
        return self._save_failure

    @property
    def end_failure(self) -> Exception | None:
        return self._end_failure

    @property
    def receipt_failure(self) -> Exception | None:
        return self._receipt_failure


class _FaultyTransaction:
    def __init__(self, inner: TableTransaction, faults: FaultyTableTransactions) -> None:
        self._inner = inner
        self._faults = faults

    def replay(self, account_id: str, command_id: str) -> Replay | None:
        if self._faults.take_blind_replay():
            return None
        return self._inner.replay(account_id, command_id)

    def table(self, table_id: TableId) -> TableRecord | EndedTable | None:
        return self._inner.table(table_id)

    def unlocked_table(self, table_id: TableId) -> TableRecord | EndedTable | None:
        return self._inner.unlocked_table(table_id)

    def game_cards(self, table_id: TableId, number: int) -> GameCards | None:
        return self._inner.game_cards(table_id, number)

    def locked_table(self, table_id: TableId) -> TableRecord | None:
        return self._inner.locked_table(table_id)

    def save_table(self, table: TableRecord, *, played_at: datetime | None) -> None:
        self._inner.save_table(table, played_at=played_at)
        if self._faults.save_failure is not None:
            raise self._faults.save_failure

    def add_table(self, table: TableRecord, opener_name: str) -> None:
        self._inner.add_table(table, opener_name)

    def end_table(self, table_id: TableId, at: datetime, ending: Ending) -> None:
        self._inner.end_table(table_id, at, ending)
        if self._faults.end_failure is not None:
            raise self._faults.end_failure

    def played_before(self, cutoff: datetime) -> tuple[TableId, ...]:
        return self._inner.played_before(cutoff)

    def forget_ended_before(self, cutoff: datetime) -> int:
        return self._inner.forget_ended_before(cutoff)

    def empty_wait(self, table_id: TableId, empty_seconds: int) -> EmptyWait:
        return self._inner.empty_wait(table_id, empty_seconds)

    def paused_facts(self, table_id: TableId) -> PausedFacts:
        return self._inner.paused_facts(table_id)

    def stamp_empty_since(self, table_id: TableId) -> None:
        self._inner.stamp_empty_since(table_id)

    def clear_empty_since(self, table_id: TableId) -> None:
        self._inner.clear_empty_since(table_id)

    def due_empty_tables(self, empty_seconds: int, limit: int) -> tuple[TableId, ...]:
        return self._inner.due_empty_tables(empty_seconds, limit)

    def unstamped_tables(self) -> tuple[TableId, ...]:
        return self._inner.unstamped_tables()

    def store_next_deal(self, table_id: TableId, seconds: float, *, replace: bool) -> None:
        self._inner.store_next_deal(table_id, seconds, replace=replace)

    def locked_next_deal_due(self, table_id: TableId) -> bool:
        return self._inner.locked_next_deal_due(table_id)

    def delete_next_deal(self, table_id: TableId) -> None:
        self._inner.delete_next_deal(table_id)

    def due_next_deals(self, limit: int) -> tuple[TableId, ...]:
        return self._inner.due_next_deals(limit)

    def due_asks(self, now: datetime, limit: int) -> tuple[TableId, ...]:
        return self._inner.due_asks(now, limit)

    def store_ask_due(self, table_id: TableId, at: datetime | None) -> None:
        self._inner.store_ask_due(table_id, at)

    def live_end_asks(self) -> tuple[LiveAsk, ...]:
        return self._inner.live_end_asks()

    def shared_seated(self, table_id: TableId, account_id: str) -> bool | None:
        return self._inner.shared_seated(table_id, account_id)

    def store_leave(self, table_id: TableId, account_id: str, hold_seconds: float, *, newest_wins: bool) -> None:
        self._inner.store_leave(table_id, account_id, hold_seconds, newest_wins=newest_wins)

    def delete_hold(self, table_id: TableId, account_id: str) -> None:
        self._inner.delete_hold(table_id, account_id)

    def locked_hold_due(self, table_id: TableId, account_id: str) -> bool:
        return self._inner.locked_hold_due(table_id, account_id)

    def due_holds(self, limit: int) -> tuple[HeldChair, ...]:
        return self._inner.due_holds(limit)

    def hold_seconds_left(self, table_id: TableId) -> dict[str, int]:
        return self._inner.hold_seconds_left(table_id)

    def locked_book_entry(self, table_id: TableId, agent_account: str) -> BookEntry | None:
        return self._inner.locked_book_entry(table_id, agent_account)

    def locked_book_entries_of(self, agent_account: str) -> Mapping[TableId, BookEntry]:
        return self._inner.locked_book_entries_of(agent_account)

    def locked_book_entries_at(self, table_id: TableId) -> Mapping[str, BookEntry]:
        return self._inner.locked_book_entries_at(table_id)

    def save_book_entry(self, table_id: TableId, agent_account: str, entry: BookEntry) -> None:
        self._inner.save_book_entry(table_id, agent_account, entry)

    def book_accounts_at(self, table_id: TableId) -> frozenset[str]:
        return self._inner.book_accounts_at(table_id)

    def add_receipt(self, receipt: Receipt) -> None:
        if self._faults.receipt_failure is not None:
            raise self._faults.receipt_failure
        self._inner.add_receipt(receipt)


class BothReadBeforeEitherWrites:
    """Holds each command after its locking read until its rival has read too, if the rival can.

    Without a row lock both rivals read the free chair and both would write; with it the second waits
    outside, the barrier breaks after its timeout and the first goes on alone. With `rivals_must_meet=True` a broken
    barrier raises instead, so a test that needs both reads at once fails when a lock keeps them apart.
    """

    def __init__(self, inner, rivals, *, rivals_must_meet=False):
        self._inner = inner
        self._rivals_must_meet = rivals_must_meet
        timeout = WAIT_DEADLINE_SECONDS if rivals_must_meet else BARRIER_TIMEOUT_SECONDS
        self._barrier = threading.Barrier(rivals, timeout=timeout)

    @contextmanager
    def begin(self):
        with self._inner.begin() as transaction:
            yield _WaitingTransaction(transaction, self._barrier, self._rivals_must_meet)


class _WaitingTransaction:
    def __init__(self, inner, barrier, rivals_must_meet):
        self._inner = inner
        self._barrier = barrier
        self._rivals_must_meet = rivals_must_meet

    def locked_table(self, table_id):
        table = self._inner.locked_table(table_id)
        if self._rivals_must_meet:
            self._barrier.wait()
        else:
            with suppress(threading.BrokenBarrierError):
                self._barrier.wait()
        return table

    # the delegation of a wrapper to the store it wraps; each wrapper has its own methods
    def __getattr__(self, name):
        return getattr(self._inner, name)


class HoldsTheRowLock:
    """Holds each command after its decision is saved, with its row lock and open transaction, until `release` is set.

    `held` is set once the command stands there, so a test reads other tables and waits behind this one's row.
    """

    def __init__(self, inner):
        self._inner = inner
        self.held = threading.Event()
        self.release = threading.Event()

    @contextmanager
    def begin(self):
        with self._inner.begin() as transaction:
            yield _HoldingTransaction(transaction, self)


class _HoldingTransaction:
    def __init__(self, inner, holder):
        self._inner = inner
        self._holder = holder

    def save_table(self, table, *, played_at):
        self._inner.save_table(table, played_at=played_at)
        self._holder.held.set()
        assert self._holder.release.wait(WAIT_DEADLINE_SECONDS), "the held command was never released"

    # the delegation of a wrapper to the store it wraps; each wrapper has its own methods
    def __getattr__(self, name):
        return getattr(self._inner, name)
