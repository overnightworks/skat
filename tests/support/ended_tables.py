from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import func, update

from skat.engine.deal import Position, positions_from
from skat.store.schema import next_deals, tables
from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.auction_plans import AUCTION_STEP
from skat.table.records import Ending, EndReason, HandProgress, Series, TableId
from tests.support.attendance import streaming
from tests.support.seated_tables import NOBODY_CONNECTED, SEATED

EMPTY_SECONDS = 0
POSTGRES_EMPTY_SECONDS = 1
OLD_CLOSER = "Anna"


def end_the_table(service, table_id, empty_seconds=EMPTY_SECONDS):
    """End the live table nobody was dealt a hand at, as the server ends one nobody came to."""
    ended = service.server_steps().end_empty_table(TableId(table_id), nullcontext(streaming()), empty_seconds)
    assert ended


def end_the_table_nobody_is_at(store, service, table_id):
    """End the live table in the in-memory store as the server does once the last one left: its note stamped the
    time since when nobody has been there, and the empty wait of no seconds is up at once.
    """
    store.stamp_empty_since(TableId(table_id))
    end_the_table(service, table_id)


def lapse_the_empty_wait(engine, table_id):
    """Make the wait of a table in Postgres up: its stamp is the database clock's, so it is moved back."""
    with engine.begin() as connection:
        connection.execute(
            update(tables)
            .where(tables.c.id == str(table_id))
            .values(empty_since=func.now() - func.make_interval(0, 0, 0, 0, 0, 0, POSTGRES_EMPTY_SECONDS + 1))
        )


def be_at_the_series_end(store, table_id):
    """The table after its series' last game, in the in-memory store: no hand and no game left to deal."""
    record = store.tables[table_id]
    store.tables[table_id] = replace(record, hand=None, progress=HandProgress(), series=Series(12, 12))


def end_as_an_opener_closed_it(transactions, table_id, at, closed_by_name=OLD_CLOSER):
    """Write the tombstone an opener's close left, which stored tables still carry."""
    with transactions.begin() as transaction:
        transaction.end_table(TableId(table_id), at, Ending(EndReason.CLOSED, closed_by_name=closed_by_name))


def pass_in(service, transactions, stored, table_id):
    """The three passes the bid route takes, in turn, which end the hand."""
    for position in (Position.MIDDLEHAND, Position.REARHAND, Position.FOREHAND):
        record = stored(transactions, table_id.value)
        seat = next(seat for seat, each in positions_from(record.dealer).items() if each is position)
        command = AuctionCommand(
            command_id=f"pass-{position.name}",
            table_id=table_id.value,
            version=record.version,
            action=AuctionAction.PASS,
            value=None,
        )
        assert service.run(AUCTION_STEP, SEATED[seat - 1], command, NOBODY_CONNECTED).refusal is None


def pause_due_in(engine, table_id, seconds):
    with engine.begin() as connection:
        connection.execute(
            update(next_deals)
            .where(next_deals.c.table_id == table_id.value)
            .values(due_at=func.now() + timedelta(seconds=seconds))
        )
