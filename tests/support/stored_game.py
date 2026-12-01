from sqlalchemy import func, insert, select, table, text

from skat.engine.deal import Position, positions_from
from skat.engine.declaration import Announcement, Declare
from skat.engine.games import GameKind
from skat.engine.play import legal_cards
from skat.store.hand_log import StepKind, hand_steps
from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.declaring import DeclaringCommand
from skat.table.hand_state import playing_of
from skat.table.playing import PlayCardCommand
from skat.table.records import Actor, CreateTable, SitDown, TableOptions


def person(name):
    return Actor(account_id=f"account-{name.lower()}", display_name=name)


def nobody_connected() -> frozenset[str]:
    return frozenset()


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


def seated_table_id(service, options=TableOptions(), series_length=None):  # noqa: B008 - TableOptions is frozen
    """A table Anna opened with Ben and Cleo seated, ready for the auction; a series of `series_length` games when
    given.
    """
    table_id = service.create(
        person("Anna"), CreateTable(command_id="command-open", options=options, series_length=series_length)
    ).id
    service.sit(person("Ben"), SitDown("command-ben", table_id, 2), nobody_connected())
    service.sit(person("Cleo"), SitDown("command-cleo", table_id, 3), nobody_connected())
    return table_id


def seated_game(service, transactions, stored, options=TableOptions()):  # noqa: B008 - TableOptions is frozen
    return Game(service, transactions, stored, seated_table_id(service, options))


def legal_card_of(record):
    """The position on turn in the record's running game and the first card it may play."""
    state = playing_of(record)
    first = state.current[0] if state.current else None
    return state.turn, legal_cards(state.hands[state.turn], first, state.declared.declaration.kind)[0]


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
        self.service.take_declaring_step(
            self.actors[Position.MIDDLEHAND],
            DeclaringCommand(command_id="declare", table_id=table_id, version=self.record.version, step=declare),
            nobody_connected(),
        )

    def _auction(self, position, action, value, command_id):
        command = AuctionCommand(
            command_id=command_id, table_id=self.table_id, version=self.record.version, action=action, value=value
        )
        self.service.take_auction_step(self.actors[position], command, nobody_connected())

    def send(self, position, card, *, command_id, version=None, service=None):
        command = PlayCardCommand(
            command_id=command_id,
            table_id=self.table_id,
            version=self.record.version if version is None else version,
            card=card,
        )
        return (service or self.service).play_card(self.actors[position], command, nobody_connected())

    def play_legally(self, number, start=1):
        for offset in range(number):
            position, card = self.legal_card()
            assert self.send(position, card, command_id=card_id(start + offset)).refusal is None
