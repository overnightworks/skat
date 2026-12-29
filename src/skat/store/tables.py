from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Final, Literal

import structlog
from sqlalchemy import Integer, and_, delete, exists, func, insert, literal, or_, select, update
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from skat.engine.bidding import PassedIn
from skat.engine.cards import DECK, Card
from skat.engine.deal import Deal, Position
from skat.store.auction import read_plans, write_plans
from skat.store.chair_rows import chair_of, nudge_values, read_seats, turn_state_values, write_chairs
from skat.store.game_list import append_game_list, game_list, read_game_cards, read_game_list
from skat.store.hand_log import forget_hand_log, read_hand_log, save_hand_log
from skat.store.kontra import kontra_no_words, read_no_words, write_no_words
from skat.store.member_book import (
    accounts_at,
    forget_table,
    locked_entries_at,
    locked_entries_of,
    locked_entry,
    save_entry,
)
from skat.store.next_deals import delete_next_deal, due_next_deals, locked_next_deal_due, store_next_deal
from skat.store.passed_in_hands import append_passed_in_hands, read_passed_in_hands
from skat.store.schema import (
    POSITION_TEXT,
    RANK_TEXT,
    SKAT_HOLDER,
    SUIT_TEXT,
    chair_holds,
    chairs,
    hand_cards,
    metadata,
    options_of,
    receipts,
    series,
    tables,
)
from skat.store.series import (
    bock_of,
    insert_series,
    last_played_series,
    mark_revision_of,
    save_series,
    series_row,
    series_with_next_settings,
)
from skat.table.hand_state import auction_of
from skat.table.look_ids import StyleId
from skat.table.records import (
    Chair,
    EndedTable,
    Ending,
    EndReason,
    FormerHolder,
    HandProgress,
    Nudges,
    Receipt,
    Refusal,
    Replay,
    SeatHeld,
    TableId,
    TableRecord,
    Visibility,
    parsed_refusal,
)
from skat.table.rules import CREATE_TABLE_COMMAND, EmptyWait, series_number_of, with_standing_ask
from skat.table.series_end import series_asked_at
from skat.table.transactions import (
    DuplicateReceiptError,
    HeldChair,
    LiveAsk,
    OccupiedChair,
    PausedFacts,
    TableTransaction,
    TableVersion,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Mapping
    from datetime import datetime

    from agents.calling import BookEntry
    from sqlalchemy import ColumnElement, Row, ScalarSelect
    from sqlalchemy.engine import Connection, Engine

    from skat.table.game_cards import GameCards
    from skat.table.records import CommandRefusal

__all__ = ["DealtHandRewrittenError", "PostgresTableTransactions", "metadata"]

UNIQUE_VIOLATION: Final = "23505"

log = structlog.get_logger()


class DealtHandRewrittenError(Exception):
    """The hand being saved differs from the one dealt, while the hand already has progress."""


def _hand_rows(table_id: str, hand: Deal) -> list[dict[str, str]]:
    held = [(POSITION_TEXT[position], cards) for position, cards in hand.hands.items()]
    held.append((SKAT_HOLDER, hand.skat))
    return [
        {"table_id": table_id, "suit": SUIT_TEXT[card.suit], "rank": RANK_TEXT[card.rank], "holder": holder}
        for holder, cards in held
        for card in cards
    ]


def _read_hand(connection: Connection, table_id: str) -> Deal | None:
    """Each holder's cards in the engine's deck order; the rows carry no order of their own."""
    held = {
        (row.suit, row.rank): row.holder
        for row in connection.execute(
            select(hand_cards.c.suit, hand_cards.c.rank, hand_cards.c.holder).where(hand_cards.c.table_id == table_id)
        )
    }
    if not held:
        return None
    by_holder: dict[str, list[Card]] = {holder: [] for holder in (*POSITION_TEXT.values(), SKAT_HOLDER)}
    for card in DECK:
        by_holder[held[SUIT_TEXT[card.suit], RANK_TEXT[card.rank]]].append(card)
    return Deal(
        forehand=tuple(by_holder[POSITION_TEXT[Position.FOREHAND]]),
        middlehand=tuple(by_holder[POSITION_TEXT[Position.MIDDLEHAND]]),
        rearhand=tuple(by_holder[POSITION_TEXT[Position.REARHAND]]),
        skat=tuple(by_holder[SKAT_HOLDER]),
    )


# The columns a table's read names. It lists them instead of selecting the table, so that a later release that drops the
# hand columns of `tables` leaves this release's read working.
_TABLE_COLUMNS: Final = (
    tables.c.id,
    tables.c.version,
    tables.c.dealer,
    tables.c.series_number,
    tables.c.visibility,
    tables.c.style,
    tables.c.end_reason,
    tables.c.empty_seconds,
    tables.c.unplayed_days,
    tables.c.closed_by_name,
    tables.c.traceparent,
    tables.c.traceparent_version,
    tables.c.waiting_since,
    tables.c.ask_due_at,
)


def _table_record(
    connection: Connection, table_id: str, *, row_lock: Literal["update", "share"] | None = "share"
) -> TableRecord | EndedTable | None:
    query = select(*_TABLE_COLUMNS).where(tables.c.id == table_id)
    if row_lock is not None:
        query = query.with_for_update(read=row_lock == "share")
    table = connection.execute(query).one_or_none()
    if table is None:
        return None
    if table.end_reason is not None:
        return EndedTable(
            TableId(table_id),
            table.version,
            Ending(EndReason(table.end_reason), table.empty_seconds, table.unplayed_days, table.closed_by_name),
            last_played_series(connection, table_id),
        )
    seats = read_seats(connection, table_id)
    hand = _read_hand(connection, table_id)
    current = series_row(connection, table_id, table.series_number)
    played = series_with_next_settings(connection, table_id, current)
    revision = mark_revision_of(played)
    version_trace = table.traceparent if table.traceparent_version == table.version else None
    logged, step_traces = read_hand_log(connection, table_id)
    options = options_of(current)
    record = TableRecord(
        id=TableId(table_id),
        version=table.version,
        chairs=tuple(chair_of(seat, revision) for seat in seats),
        dealer=table.dealer,
        hand=hand,
        progress=replace(
            logged,
            no_words=read_no_words(connection, table_id),
            seats_held=frozenset(SeatHeld(account_id, seat.seat) for seat in seats for account_id in seat.held_in_hand),
            former_holders=frozenset(
                FormerHolder(seat.seat, seat.former_holder_name)
                for seat in seats
                if seat.former_holder_name is not None
            ),
            plans=frozenset() if hand is None else read_plans(connection, table_id),
        ),
        game_list=read_game_list(connection, table_id, table.series_number),
        passed_in_hands=()
        if options.baguette is None
        else read_passed_in_hands(connection, table_id, table.series_number),
        series=played,
        options=options,
        bock=bock_of(current),
        visibility=Visibility(table.visibility),
        style=StyleId(table.style),
        waiting_since=table.waiting_since,
        traces=replace(step_traces, version=version_trace),
        ask_due_at=table.ask_due_at,
    )
    return with_standing_ask(record)


def read_table_unlocked(connection: Connection, table_id: str) -> TableRecord | EndedTable | None:
    """The table as `connection`'s transaction sees it, with no lock on its row, for a reader that holds no command
    back. In a transaction that does not read one snapshot its statements may see different moments, so a commit
    between them shows in part. The standing read takes that: of the table it uses only whether a hand was ever dealt,
    which stays until the table ends, the chairs and who sits on them.
    """
    return _table_record(connection, table_id, row_lock=None)


def _forget_played_hand(connection: Connection, table_id: str) -> None:
    """A played-out or aborted hand keeps nothing but its list entry, if it has one: its cards, its answers of no word
    and its log go.
    """
    for rows in (hand_cards, kontra_no_words):
        connection.execute(delete(rows).where(rows.c.table_id == table_id))
    forget_hand_log(connection, table_id)


@dataclass(frozen=True)
class HandMoment:
    """What a save does to the stored hand: `dealt` a new one, `forgot` the steps of one played out or aborted, or
    `passed_in` one whose auction passed it in, whose steps stay until the next deal.
    """

    dealt: bool
    forgot: bool
    passed_in: bool


def _hand_moment(connection: Connection, table: TableRecord, series_number: int) -> HandMoment:
    """What saving `table` does to the stored hand; a hand with progress that differs from the one dealt raises."""
    table_id = table.id.value
    dealt = _read_hand(connection, table_id)
    ended = dealt is not None and table.hand is None
    aborted = ended and table.progress.aborted
    passed_in = ended and isinstance(auction_of(table).result, PassedIn)
    played_out = ended and len(table.game_list) > len(read_game_list(connection, table_id, series_number))
    if dealt is not None and table.hand != dealt and table.progress != HandProgress() and not (passed_in or aborted):
        message = f"the hand saved for table {table_id} differs from the one dealt"
        raise DealtHandRewrittenError(message)
    return HandMoment(dealt=table.hand is not None and dealt is None, forgot=played_out or aborted, passed_in=passed_in)


def _write_table_row(connection: Connection, table: TableRecord, played_at: datetime | None) -> None:
    """The row's own columns: the visibility and the opener's name are written by `add_table` and never here; no time
    leaves the last played time as it is. The wait start is the record's own, which the service stamps where it moves
    the version, so a save that leaves the version writes back the start the record was read with.
    """
    played = {} if played_at is None else {"last_played_at": played_at}
    connection.execute(
        update(tables)
        .where(tables.c.id == table.id.value)
        .values(
            version=table.version,
            waiting_since=table.waiting_since,
            ask_due_at=table.ask_due_at,
            traceparent=table.traces.version,
            traceparent_version=None if table.traces.version is None else table.version,
            dealer=table.dealer,
            style=table.style,
            **played,
            series_number=series_number_of(table),
        )
    )


def _save_beside_the_log(connection: Connection, table: TableRecord, played_at: datetime | None) -> HandMoment:
    """Store all of the table but its hand's log: the table row's own columns, the series, the deal, the game list, the
    passed-in hands, the chairs, the plans and the answers of no word.
    """
    table_id = table.id.value
    series_number = series_number_of(table)
    moment = _hand_moment(connection, table, series_number)
    _write_table_row(connection, table, played_at)
    save_series(connection, table)
    if table.options.baguette is not None:
        append_passed_in_hands(connection, table_id, series_number, table.passed_in_hands)
    if moment.passed_in or moment.forgot:
        connection.execute(delete(hand_cards).where(hand_cards.c.table_id == table_id))
    append_game_list(connection, table_id, series_number, table.game_list, played_at)
    if moment.dealt and table.hand is not None:
        connection.execute(insert(hand_cards), _hand_rows(table_id, table.hand))
    write_no_words(connection, table_id, table.progress.no_words)
    write_chairs(connection, table)
    write_plans(connection, table)
    return moment


def _turn_statement_times_of_table() -> ScalarSelect[list[datetime]]:
    """The time of each statement among the table's chairs that its sitters stated, in seat order, as a correlated
    subquery: every chair keeps its own time, so a statement stamped earlier than another chair's still shows.
    """
    chair = aliased(chairs)
    return (
        select(func.array_agg(aggregate_order_by(chair.c.turn_state_at, chair.c.seat)))
        .where(chair.c.table_id == tables.c.id, chair.c.turn_state_account == chair.c.account_id)
        .scalar_subquery()
    )


def _nudge_times_of_table() -> ScalarSelect[list[datetime]]:
    """The time of the last nudge of each chair of the table that was made at the table's current version, in seat
    order, as a correlated subquery: a nudge moves no version, so it shows here and nowhere else.
    """
    chair = aliased(chairs)
    return (
        select(func.array_agg(aggregate_order_by(chair.c.nudged_at, chair.c.seat)))
        .where(chair.c.table_id == tables.c.id, chair.c.nudge_version == tables.c.version)
        .scalar_subquery()
    )


def _table_version_of(row: Row[*tuple[Any, ...]]) -> TableVersion:
    return TableVersion(
        TableId(row.id), row.version, tuple(row.turn_statement_times or ()), tuple(row.nudge_times or ())
    )


# A table that is open and not dealt on: the only kind an empty wait runs at.
_IS_LIVE_UNDEALT: ColumnElement[bool] = and_(tables.c.end_reason.is_(None), tables.c.dealer.is_(None))


def _empty_wait_is_up(empty_seconds: int) -> ColumnElement[bool]:
    """Whether a table's wait of `empty_seconds` since its `empty_since` is up on the database's clock; null while the
    time is unset.
    """
    return tables.c.empty_since + func.make_interval(0, 0, 0, 0, 0, 0, literal(empty_seconds)) <= func.now()


def _hold_of(table_id: TableId, account_id: str) -> tuple[ColumnElement[bool], ...]:
    return chair_holds.c.table_id == table_id.value, chair_holds.c.account_id == account_id


def _stored_refusal(token: str, command: str) -> CommandRefusal:
    """The refusal a receipt holds. A newer release beside this one may have stored a token this one does not know;
    the command was refused all the same and changed nothing.
    """
    try:
        return parsed_refusal(token)
    except KeyError:
        log.warning("receipt.refusal_unknown", reason=token, command=command)
        return Refusal.NOT_ALLOWED


def lock_tables(connection: Connection, where: ColumnElement[bool]) -> None:
    """Lock the rows of the tables `where` selects until the transaction of `connection` ends, in the order of their
    ids, in which every writer that holds several takes them, so that two of them never wait for each other.
    """
    connection.execute(select(tables.c.id).where(where).order_by(tables.c.id).with_for_update())


def table_transaction_on(connection: Connection) -> TableTransaction:
    """The tables' transaction on a connection whose transaction the caller began and ends."""
    return _PostgresTableTransaction(connection)


class _PostgresTableTransaction:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._holds_row = False

    def replay(self, account_id: str, command_id: str) -> Replay | None:
        receipt = self._connection.execute(
            select(
                receipts.c.command,
                receipts.c.payload,
                receipts.c.table_id,
                receipts.c.refusal,
                receipts.c.holder,
            ).where(receipts.c.account_id == account_id, receipts.c.command_id == command_id)
        ).one_or_none()
        if receipt is None:
            return None
        # A command that already holds its table's row reads the receipt's table unlocked: a lock here could cycle
        # with a command at that table. A command holding no row reads it under the shared lock.
        table = _table_record(self._connection, receipt.table_id, row_lock=None if self._holds_row else "share")
        # The forgetting sweep deletes an ended table with its receipts: a receipt read before the sweep commits can
        # find its table gone, and a receipt that expired answers as none.
        if table is None:
            return None
        return Replay(
            command=receipt.command,
            payload=receipt.payload,
            table=table,
            refusal=None if receipt.refusal is None else _stored_refusal(receipt.refusal, receipt.command),
            holder=receipt.holder,
        )

    def table(self, table_id: TableId) -> TableRecord | EndedTable | None:
        return _table_record(self._connection, table_id.value)

    def unlocked_table(self, table_id: TableId) -> TableRecord | EndedTable | None:
        return read_table_unlocked(self._connection, table_id.value)

    def locked_table(self, table_id: TableId) -> TableRecord | None:
        self._holds_row = True
        table = _table_record(self._connection, table_id.value, row_lock="update")
        return table if isinstance(table, TableRecord) else None

    def save_turn_state(self, table_id: TableId, chair: Chair) -> None:
        self._connection.execute(
            update(chairs)
            .where(chairs.c.table_id == table_id.value, chairs.c.seat == chair.seat)
            .values(**turn_state_values(chair))
        )

    def save_nudges(self, table_id: TableId, seat: int, nudges: Nudges) -> None:
        self._connection.execute(
            update(chairs)
            .where(chairs.c.table_id == table_id.value, chairs.c.seat == seat)
            .values(**nudge_values(nudges))
        )

    def game_cards(self, table_id: TableId, series_number: int, number: int) -> GameCards | None:
        return read_game_cards(self._connection, table_id.value, series_number, number)

    def save_table(self, table: TableRecord, *, played_at: datetime | None) -> None:
        moment = _save_beside_the_log(self._connection, table, played_at)
        save_hand_log(self._connection, table, rewrite=moment.dealt or moment.forgot)

    def add_table(self, table: TableRecord, opener_name: str) -> None:
        self._connection.execute(
            insert(tables).values(
                id=table.id.value,
                version=table.version,
                waiting_since=table.waiting_since,
                traceparent=table.traces.version,
                traceparent_version=None if table.traces.version is None else table.version,
                opener_name=opener_name,
                series_number=series_number_of(table),
                visibility=table.visibility.value,
            )
        )
        insert_series(self._connection, table)
        self._connection.execute(
            insert(chairs),
            [
                {
                    "table_id": table.id.value,
                    "seat": chair.seat,
                    "account_id": None if chair.occupant is None else chair.occupant.account_id,
                    "display_name": None if chair.occupant is None else chair.occupant.display_name,
                    "occupant_kind": None if chair.occupant is None else chair.occupant.kind.value,
                    "owner_account": None if chair.occupant is None else chair.occupant.owner_account,
                    "seated_at": chair.seated_at,
                }
                for chair in table.chairs
            ],
        )

    def end_table(self, table_id: TableId, at: datetime, ending: Ending) -> None:
        self._connection.execute(
            update(tables)
            .where(tables.c.id == table_id.value)
            .values(
                version=tables.c.version + 1,
                dealer=None,
                last_played_at=None,
                opener_name=None,
                ended_at=at,
                end_reason=ending.reason.value,
                empty_seconds=ending.empty_seconds,
                unplayed_days=ending.unplayed_days,
                closed_by_name=ending.closed_by_name,
            )
        )
        _forget_played_hand(self._connection, table_id.value)
        self._connection.execute(delete(chairs).where(chairs.c.table_id == table_id.value))
        self._connection.execute(delete(chair_holds).where(chair_holds.c.table_id == table_id.value))
        delete_next_deal(self._connection, table_id.value)
        forget_table(self._connection, table_id.value)
        self._connection.execute(
            delete(receipts).where(receipts.c.table_id == table_id.value, receipts.c.command != CREATE_TABLE_COMMAND)
        )

    def played_before(self, cutoff: datetime) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id in self._connection.execute(
                select(tables.c.id)
                .where(tables.c.end_reason.is_(None), tables.c.last_played_at <= cutoff)
                .order_by(tables.c.id)
            ).scalars()
        )

    def forget_ended_before(self, cutoff: datetime) -> int:
        due = tables.c.ended_at <= cutoff
        without_a_game = and_(due, ~exists().where(game_list.c.table_id == tables.c.id))
        naming_its_closer = and_(due, tables.c.closed_by_name.is_not(None))
        # Whatever it writes hangs on one of these tables, so they are locked first, as every writer of several does.
        lock_tables(self._connection, or_(without_a_game, naming_its_closer))
        gameless = select(tables.c.id).where(without_a_game).scalar_subquery()
        self._connection.execute(delete(receipts).where(receipts.c.table_id.in_(gameless)))
        self._connection.execute(delete(series).where(series.c.table_id.in_(gameless)))
        deleted = self._connection.execute(delete(tables).where(tables.c.id.in_(gameless))).rowcount
        self._connection.execute(update(tables).where(naming_its_closer).values(closed_by_name=None))
        return deleted

    def empty_wait(self, table_id: TableId, empty_seconds: int) -> EmptyWait:
        stamped, up = self._connection.execute(
            select(tables.c.empty_since.is_not(None), _empty_wait_is_up(empty_seconds)).where(
                tables.c.id == table_id.value
            )
        ).one()
        if not stamped:
            return EmptyWait.UNSET
        return EmptyWait.UP if up else EmptyWait.RUNNING

    def paused_facts(self, table_id: TableId) -> PausedFacts:
        row = self._connection.execute(
            select(tables.c.last_played_at, tables.c.opener_name).where(tables.c.id == table_id.value)
        ).one()
        return PausedFacts(row.last_played_at, row.opener_name)

    def stamp_empty_since(self, table_id: TableId) -> None:
        self._connection.execute(update(tables).where(tables.c.id == table_id.value).values(empty_since=func.now()))

    def clear_empty_since(self, table_id: TableId) -> None:
        self._connection.execute(update(tables).where(tables.c.id == table_id.value).values(empty_since=None))

    def due_empty_tables(self, empty_seconds: int, limit: int) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id in self._connection.execute(
                select(tables.c.id)
                .where(_IS_LIVE_UNDEALT, _empty_wait_is_up(empty_seconds))
                .order_by(tables.c.empty_since)
                .limit(limit)
            ).scalars()
        )

    def unstamped_tables(self) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id in self._connection.execute(
                select(tables.c.id).where(_IS_LIVE_UNDEALT, tables.c.empty_since.is_(None)).order_by(tables.c.id)
            ).scalars()
        )

    def live_end_asks(self) -> tuple[LiveAsk, ...]:
        asking = self._connection.execute(
            select(series.c.table_id)
            .join(tables, (tables.c.id == series.c.table_id) & (tables.c.series_number == series.c.number))
            .where(
                tables.c.end_reason.is_(None),
                or_(series.c.end_proposer.is_not(None), series.c.new_series_asked_at.is_not(None)),
            )
            .order_by(series.c.table_id)
        ).scalars()
        records = (_table_record(self._connection, table_id, row_lock=None) for table_id in asking.all())
        asks = (
            LiveAsk(record.id, asked_at)
            for record in records
            if isinstance(record, TableRecord)
            and record.series is not None
            and (asked_at := series_asked_at(record.series)) is not None
        )
        return tuple(asks)

    def shared_seated(self, table_id: TableId, account_id: str) -> bool | None:
        self._holds_row = True
        row = self._connection.execute(
            select(tables.c.end_reason).where(tables.c.id == table_id.value).with_for_update(read=True)
        ).one_or_none()
        if row is None or row.end_reason is not None:
            return None
        # A second statement: under read committed, the locking one kept the snapshot it took before it waited for a
        # command's commit, so it would read the chairs as they were before that command seated or unseated anyone.
        seated = exists().where(chairs.c.table_id == table_id.value, chairs.c.account_id == account_id)
        return self._connection.execute(select(seated)).scalar_one()

    def store_leave(self, table_id: TableId, account_id: str, hold_seconds: float, *, newest_wins: bool) -> None:
        seated = (
            select(
                chairs.c.table_id,
                chairs.c.account_id,
                func.now() + func.make_interval(0, 0, 0, 0, 0, 0, literal(hold_seconds)),
            )
            .join(tables, tables.c.id == chairs.c.table_id)
            .where(
                chairs.c.table_id == table_id.value,
                chairs.c.account_id == account_id,
                tables.c.end_reason.is_(None),
            )
        )
        written = upsert(chair_holds).from_select(["table_id", "account_id", "due_at"], seated)
        held = [chair_holds.c.table_id, chair_holds.c.account_id]
        self._connection.execute(
            written.on_conflict_do_update(index_elements=held, set_={"due_at": written.excluded.due_at})
            if newest_wins
            else written.on_conflict_do_nothing(index_elements=held)
        )

    def delete_hold(self, table_id: TableId, account_id: str) -> None:
        self._connection.execute(delete(chair_holds).where(*_hold_of(table_id, account_id)))

    def locked_hold_due(self, table_id: TableId, account_id: str) -> bool:
        due = self._connection.execute(
            select(chair_holds.c.due_at <= func.now()).where(*_hold_of(table_id, account_id)).with_for_update()
        ).scalar_one_or_none()
        return bool(due)

    def due_holds(self, limit: int) -> tuple[HeldChair, ...]:
        return tuple(
            HeldChair(TableId(row.table_id), row.account_id)
            for row in self._connection.execute(
                select(chair_holds.c.table_id, chair_holds.c.account_id)
                .where(chair_holds.c.due_at <= func.now())
                .order_by(chair_holds.c.due_at)
                .limit(limit)
            )
        )

    def hold_seconds_left(self, table_id: TableId) -> dict[str, int]:
        left = func.greatest(0, func.ceil(func.extract("epoch", chair_holds.c.due_at - func.now()))).cast(Integer)
        return {
            row.account_id: row.left
            for row in self._connection.execute(
                select(chair_holds.c.account_id, left.label("left")).where(chair_holds.c.table_id == table_id.value)
            )
        }

    def store_next_deal(self, table_id: TableId, seconds: float, *, replace: bool) -> None:
        store_next_deal(self._connection, table_id.value, seconds, replace=replace)

    def locked_next_deal_due(self, table_id: TableId) -> bool:
        return locked_next_deal_due(self._connection, table_id.value)

    def delete_next_deal(self, table_id: TableId) -> None:
        delete_next_deal(self._connection, table_id.value)

    def due_next_deals(self, limit: int) -> tuple[TableId, ...]:
        return tuple(TableId(table_id) for table_id in due_next_deals(self._connection, limit))

    def due_asks(self, now: datetime, limit: int) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id in self._connection.execute(
                select(tables.c.id).where(tables.c.ask_due_at <= now).order_by(tables.c.ask_due_at).limit(limit)
            ).scalars()
        )

    def store_ask_due(self, table_id: TableId, at: datetime | None) -> None:
        self._connection.execute(update(tables).where(tables.c.id == table_id.value).values(ask_due_at=at))

    def tables_of(self, account_id: str) -> tuple[TableVersion, ...]:
        return tuple(
            _table_version_of(row)
            for row in self._connection.execute(
                select(
                    tables.c.id,
                    tables.c.version,
                    _turn_statement_times_of_table().label("turn_statement_times"),
                    _nudge_times_of_table().label("nudge_times"),
                )
                .join(chairs, chairs.c.table_id == tables.c.id)
                .where(chairs.c.account_id == account_id, tables.c.end_reason.is_(None))
                .order_by(tables.c.id)
            )
        )

    def open_table_ids(self) -> tuple[TableId, ...]:
        return tuple(
            TableId(table_id)
            for table_id in self._connection.execute(
                select(tables.c.id)
                .where(tables.c.end_reason.is_(None), tables.c.visibility == Visibility.OPEN.value)
                .order_by(tables.c.id)
            ).scalars()
        )

    def versions_of(self, table_ids: Iterable[TableId]) -> tuple[TableVersion, ...]:
        return tuple(
            _table_version_of(row)
            for row in self._connection.execute(
                select(
                    tables.c.id,
                    tables.c.version,
                    _turn_statement_times_of_table().label("turn_statement_times"),
                    _nudge_times_of_table().label("nudge_times"),
                )
                .where(tables.c.id.in_([table_id.value for table_id in table_ids]), tables.c.end_reason.is_(None))
                .order_by(tables.c.id)
            )
        )

    def chairs_taken_by(self, table_ids: Iterable[TableId], account_ids: frozenset[str]) -> frozenset[OccupiedChair]:
        return frozenset(
            OccupiedChair(TableId(row.table_id), row.account_id)
            for row in self._connection.execute(
                select(chairs.c.table_id, chairs.c.account_id).where(
                    chairs.c.table_id.in_([table_id.value for table_id in table_ids]),
                    chairs.c.account_id.in_(account_ids),
                )
            )
        )

    def locked_book_entry(self, table_id: TableId, agent_account: str) -> BookEntry | None:
        return locked_entry(self._connection, table_id.value, agent_account)

    def locked_book_entries_of(self, agent_account: str) -> Mapping[TableId, BookEntry]:
        return locked_entries_of(self._connection, agent_account)

    def locked_book_entries_at(self, table_id: TableId) -> Mapping[str, BookEntry]:
        return locked_entries_at(self._connection, table_id.value)

    def save_book_entry(self, table_id: TableId, agent_account: str, entry: BookEntry) -> None:
        save_entry(self._connection, table_id.value, agent_account, entry)

    def book_accounts_at(self, table_id: TableId) -> frozenset[str]:
        return accounts_at(self._connection, table_id.value)

    def add_receipt(self, receipt: Receipt) -> None:
        try:
            self._connection.execute(
                insert(receipts).values(
                    account_id=receipt.account_id,
                    command_id=receipt.command_id,
                    command=receipt.command,
                    payload=receipt.payload,
                    table_id=receipt.table_id.value,
                    refusal=receipt.refusal,
                    holder=receipt.holder,
                )
            )
        except IntegrityError as failure:
            if getattr(failure.orig, "sqlstate", None) == UNIQUE_VIOLATION:
                raise DuplicateReceiptError from failure
            raise


class PostgresTableTransactions:
    """One Postgres transaction per `begin`: it commits when the block ends and rolls back when it raises."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def begin(self) -> Generator[TableTransaction]:
        with self._engine.begin() as connection:
            yield _PostgresTableTransaction(connection)
