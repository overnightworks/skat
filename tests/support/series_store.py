import threading

from sqlalchemy import select

from skat.engine.deal import Position, positions_from
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.store.schema import series
from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.auction_plans import AUCTION_STEP
from skat.table.ready import NEW_SERIES, NewSeriesCommand
from skat.table.records import TableId, TableOptions
from tests.support.attendance import streaming
from tests.support.open_chairs import actor_at
from tests.support.seated_tables import SEATED

OPENER, VISITOR, THIRD_PLAYER = SEATED
PEOPLE = {1: OPENER, 2: VISITOR, 3: THIRD_PLAYER}
ALL_THREE = frozenset(person.account_id for person in PEOPLE.values())
# The order the three players of a new hand speak in when all of them pass.
PASSING_ORDER = (Position.MIDDLEHAND, Position.REARHAND, Position.FOREHAND)


def read(transactions, table_id):
    with transactions.begin() as transaction:
        return transaction.table(TableId(table_id))


def seat_on(record, position):
    """The seat that sits on `position` in the table's hand."""
    return next(seat for seat, each in positions_from(record.dealer).items() if each is position)


def pass_command(record, table_id):
    """The pass of the player to speak; the id is one per table and version, so no later pass replays it."""
    return AuctionCommand(f"pass-{table_id}-{record.version}", table_id, record.version, AuctionAction.PASS, None)


def pass_on(service, transactions, table_id, position):
    """The pass of whoever sits on `position` in the running hand."""
    record = read(transactions, table_id)
    sitter = actor_at(record, seat_on(record, position))
    assert service.run(AUCTION_STEP, sitter, pass_command(record, table_id), streaming()).refusal is None


def pass_the_hand_in(service, transactions, table_id):
    """The three passes in turn, each by whoever sits there, which end the hand."""
    for position in PASSING_ORDER:
        pass_on(service, transactions, table_id, position)


def tap_all(service, table_id, round_name="new-series", series=1, settings=0):
    for seat, person in PEOPLE.items():
        command = NewSeriesCommand(f"{round_name}-{seat}", table_id, series, settings)
        assert service.run(NEW_SERIES, person, command, streaming(ALL_THREE)).refusal is None


def race(first, second):
    answers = {}

    def run(name, call):
        answers[name] = call()

    threads = [threading.Thread(target=run, args=item) for item in (("first", first), ("second", second))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return answers


def kontra_options(reach):
    return TableOptions(kontra=KontraOptions(KontraSayer.ANY_OPPONENT, reach, KontraDeadline.OWN_CARD))


FIRST_SERIES_OPTIONS = kontra_options(KontraReach.KONTRA_RE_STANDINGS)
SECOND_SERIES_OPTIONS = kontra_options(KontraReach.KONTRA_RE)


def series_rows(engine, table_id):
    with engine.connect() as connection:
        return connection.execute(select(series).where(series.c.table_id == table_id).order_by(series.c.number)).all()
