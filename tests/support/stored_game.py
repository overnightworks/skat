from datetime import UTC, datetime

from sqlalchemy import func, insert, select, table, text

from skat.engine.cards import DECK
from skat.engine.deal import Position, positions_from
from skat.engine.declaration import Announcement, Declare
from skat.engine.games import GameKind
from skat.engine.play import legal_cards
from skat.engine.ramsch import RAMSCH_PLAYS_AS, RamschPlaying, play_ramsch_card
from skat.store.hand_log import StepKind, hand_steps
from skat.store.migrate import create_store_engine
from skat.store.tables import PostgresTableTransactions
from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.auction_plans import AUCTION_STEP
from skat.table.declaring import DECLARING_STEP, DeclaringCommand
from skat.table.hand_state import game_of
from skat.table.playing import PLAY_CARD, PlayCardCommand
from skat.table.records import Actor, Ending
from skat.table.service import TableService
from skat.web.settings import DEFAULT_EMPTY_TABLE_SECONDS
from tests.support.attendance import streaming
from tests.support.played_game import after_the_first_game
from tests.support.seated_tables import seated_table


def person(name):
    return Actor(account_id=f"account-{name.lower()}", display_name=name)


def nobody_connected():
    return streaming()


def card_id(number):
    return f"card-{number}"


def a_step_appended(engine, table_id, kind, **columns):
    """The table's stored log with one step of `kind` after its last, as a store the engine refuses could hold it."""
    with engine.begin() as connection:
        last = connection.execute(
            select(func.max(hand_steps.c.ordinal)).where(hand_steps.c.table_id == table_id)
        ).scalar_one()
        connection.execute(insert(hand_steps).values(table_id=table_id, ordinal=last + 1, kind=kind.value, **columns))


AUCTION_STEPS = (StepKind.BID, StepKind.HOLD, StepKind.PASS, StepKind.PLAY)
PUSHING_STEPS = (StepKind.STAGE_TAKE, StepKind.STAGE_PUT, StepKind.STAGE_PUSH, StepKind.STAGE_GRAND_HAND)
DECLARING_STEPS = (StepKind.TAKE_SKAT, StepKind.PUT_BACK, StepKind.DECLARE)


def count_rows(engine, name):
    with engine.connect() as connection:
        return connection.execute(select(func.count()).select_from(table(name))).scalar_one()


def count_steps_of_kind(engine, *kinds):
    """The steps of the stored hand log that are of one of `kinds`."""
    with engine.connect() as connection:
        return connection.execute(
            select(func.count()).select_from(hand_steps).where(hand_steps.c.kind.in_([kind.value for kind in kinds]))
        ).scalar_one()


def next_deals(engine):
    """The stored next-deal pauses: the table id and due time of each."""
    with engine.connect() as connection:
        return connection.execute(text("SELECT table_id, due_at FROM next_deals ORDER BY table_id")).all()


def seated_table_id(service, options=None, series_length=None):
    """A table Anna opened with Ben and Cleo seated, ready for the auction; a series of `series_length` games when
    given.
    """
    return seated_table(service, options=options, series_length=series_length).value


def seated_game(service, transactions, stored, options=None):
    return Game(service, transactions, stored, seated_table_id(service, options))


def legal_card_of(record):
    """The position on turn in the record's running game, a Ramsch included, and the first card it may play."""
    state = game_of(record)
    first = state.current[0] if state.current else None
    kind = RAMSCH_PLAYS_AS if isinstance(state, RamschPlaying) else state.declared.declaration.kind
    return state.turn, legal_cards(state.hands[state.turn], first, kind)[0]


class PlaysOfRecord:
    """The base of a test table that reads the cards played from its `record`."""

    @property
    def plays(self):
        return self.record.progress.plays


class StoredHand(PlaysOfRecord):
    """A table of the Postgres tests: its service, its transactions and the reader of its stored record."""

    def __init__(self, service, transactions, stored, table_id):
        self.service = service
        self.transactions = transactions
        self.stored = stored
        self.table_id = table_id

    @property
    def record(self):
        return self.stored(self.transactions, self.table_id)

    def legal_card(self):
        return legal_card_of(self.record)

    def play_ramsch(self, number):
        """The first `number` cards of the Ramsch, each the first in deck order its player may play; `self.actors` names
        the player of each position.
        """
        for _ in range(number):
            state = game_of(self.record)
            assert isinstance(state, RamschPlaying)
            card = next(
                each
                for each in DECK
                if each in state.hands[state.turn] and play_ramsch_card(state, state.turn, each).refusal is None
            )
            # A table's version names one card however many Ramsches it plays.
            command = PlayCardCommand(f"ramsch-{self.record.version}", self.table_id, self.record.version, card)
            assert self.service.run(PLAY_CARD, self.actors[state.turn], command, streaming()).refusal is None


class Game(StoredHand):
    """A table whose middlehand won at 18 and declared a Herz Hand game; forehand leads."""

    def __init__(self, service, transactions, stored, table_id):
        super().__init__(service, transactions, stored, table_id)
        by_seat = {1: person("Anna"), 2: person("Ben"), 3: person("Cleo")}
        self.actors = {position: by_seat[seat] for seat, position in positions_from(self.record.dealer).items()}
        self._auction(Position.MIDDLEHAND, AuctionAction.BID, 18, "bid")
        self._auction(Position.FOREHAND, AuctionAction.PASS, None, "forehand-passes")
        self._auction(Position.REARHAND, AuctionAction.PASS, None, "rearhand-passes")
        declare = Declare(GameKind.HERZ, hand=True, ouvert=False, announcement=Announcement.NONE)
        self.service.run(
            DECLARING_STEP,
            self.actors[Position.MIDDLEHAND],
            DeclaringCommand(command_id="declare", table_id=table_id, version=self.record.version, step=declare),
            streaming(),
        )

    def _auction(self, position, action, value, command_id):
        command = AuctionCommand(
            command_id=command_id, table_id=self.table_id, version=self.record.version, action=action, value=value
        )
        self.service.run(AUCTION_STEP, self.actors[position], command, streaming())

    def send(self, position, card, *, command_id, version=None, service=None):
        command = PlayCardCommand(
            command_id=command_id,
            table_id=self.table_id,
            version=self.record.version if version is None else version,
            card=card,
        )
        return (service or self.service).run(PLAY_CARD, self.actors[position], command, streaming())

    def play_legally(self, number, start=1):
        for offset in range(number):
            position, card = self.legal_card()
            assert self.send(position, card, command_id=card_id(start + offset)).refusal is None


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
