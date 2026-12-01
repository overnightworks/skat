from datetime import UTC, datetime

from skat.store.migrate import create_store_engine
from skat.store.tables import PostgresTableTransactions
from skat.table.records import Actor, CreateTable, Ending, SendAway, SitDown, TableId
from skat.table.service import TableService
from skat.web.settings import DEFAULT_EMPTY_TABLE_SECONDS
from tests.support.attendance import streaming
from tests.support.played_game import after_the_first_game

NOBODY_CONNECTED = streaming()
OPENER = Actor(account_id="account-anna", display_name="Anna")
SEATED = (
    OPENER,
    Actor(account_id="account-ben", display_name="Ben"),
    Actor(account_id="account-cleo", display_name="Cleo"),
)


def seated_table(service, name, seats=3, series_length=None):
    """A table with the opener and the next `seats - 1` people seated; the third sitting deals the first hand."""
    table_id = service.create(OPENER, CreateTable(command_id=f"open-{name}", series_length=series_length)).id
    for seat, actor in enumerate(SEATED[1:seats], start=2):
        service.sit(actor, SitDown(f"sit-{name}-{seat}", table_id, seat), NOBODY_CONNECTED)
    return TableId(table_id)


def table_with_sitters(service, opener, *sitters):
    """The id of a table `opener` opened where each (actor, seat) of `sitters` sat down; a sitting's command id names
    the actor.
    """
    table_id = service.create(opener, CreateTable(command_id="command-open")).id
    for actor, seat in sitters:
        service.sit(actor, SitDown(f"command-{actor.display_name.lower()}", table_id, seat), NOBODY_CONNECTED)
    return table_id


def send_away_by_opener(service, table_id, opener, agent):
    """`opener`, connected to the table, sends the seated `agent` away."""
    return service.send_away(
        opener,
        SendAway("command-away", table_id, agent.account_id),
        streaming(frozenset({opener.account_id})),
        is_member=True,
    )


def undealt_table(service, name):
    return seated_table(service, name, seats=2)


def save(transactions, record):
    with transactions.begin() as transaction:
        transaction.save_table(record, played_at=None)


def listed_game(service, transactions, stored, name):
    table_id = seated_table(service, name)
    save(transactions, after_the_first_game(stored(transactions, table_id.value)))
    return table_id


ENDED_AT = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def ended_at(transactions, table_id, ending=None):
    with transactions.begin() as transaction:
        assert transaction.locked_table(table_id) is not None
        transaction.end_table(table_id, ENDED_AT, ending or Ending.empty(DEFAULT_EMPTY_TABLE_SECONDS))


def restarted(database_url):
    engine = create_store_engine(database_url)
    return engine, TableService(PostgresTableTransactions(engine))


def actor(account_id):
    return Actor(account_id=account_id, display_name="Anna")


def actor_of(position):
    return Actor(account_id=f"account-{position.name.lower()}", display_name=position.name)
