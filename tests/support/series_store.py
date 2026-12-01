import threading

from sqlalchemy import select

from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.store.schema import series
from skat.table.ready import NEW_SERIES, NewSeriesCommand
from skat.table.records import TableId, TableOptions
from tests.support.attendance import streaming
from tests.support.seated_tables import SEATED

OPENER, VISITOR, THIRD_PLAYER = SEATED
PEOPLE = {1: OPENER, 2: VISITOR, 3: THIRD_PLAYER}
ALL_THREE = frozenset(person.account_id for person in PEOPLE.values())


def read(transactions, table_id):
    with transactions.begin() as transaction:
        return transaction.table(TableId(table_id))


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
