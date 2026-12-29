"""A person and an agent with a row in every place Skat keeps about them, beside two others and a namesake, written
through the store's own writes into a test's Postgres.

`seed_people` writes the whole scene once. Anna is a person, Mozart an agent whose shown name differs from its
username; Benedikt and Cleopatra are the others, and the namesake is another account shown as Anna.
"""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from agents.calling import BookEntry, CallOutcome, EndedCall
from agents.turn import StopOutcome
from sqlalchemy import insert, update
from webauth.ports import AccountKind, OthersAction

from skat.engine.cards import DECK
from skat.engine.deal import Deal, Position
from skat.engine.kontra import Word, WordSaid
from skat.engine.tricks import CardPlayed
from skat.store.accounts import PostgresAccounts
from skat.store.migrate import create_store_engine
from skat.store.people import SkatPersonHoldings
from skat.store.rule_sets import PostgresRuleSets
from skat.store.schema import chair_holds, chairs, web_push_subscriptions
from skat.store.tables import PostgresTableTransactions
from skat.store.web_push_subscriptions import PostgresWebPushSubscriptions
from skat.table.game_cards import SeatedCard
from skat.table.game_list import PassedInHand
from skat.table.records import (
    BaguetteOptions,
    BidLimit,
    Chair,
    Ending,
    EndReason,
    FormerHolder,
    GiveUpAsked,
    HandProgress,
    JumpTo,
    Nudges,
    Occupant,
    OccupantKind,
    PlanMode,
    Receipt,
    Refusal,
    RuleSetId,
    SeatHeld,
    SeatPlan,
    Series,
    TableId,
    TableOptions,
    TurnStatement,
)
from skat.table.rule_sets import RuleSet
from skat.table.rules import CREATE_TABLE_COMMAND, SIT_DOWN_COMMAND
from skat.table.send_away import SEND_AWAY_COMMAND
from tests.support.calls import open_invitation
from tests.support.played_game import a_game_cards, a_ramsch_entry, an_end_proposal, an_entry, declared_herz_hand
from tests.support.postgres import created_database
from tests.support.seated_tables import a_table

if TYPE_CHECKING:
    from webauth.ports import PersonCounts

ANNA = "subject-anna-3f"
BENEDIKT = "subject-benedikt-7c"
CLEOPATRA = "subject-cleopatra-9d"
NAMESAKE = "subject-namesake-1a"
HAYDN = "subject-haydn-agent"
BACH = "subject-bach-agent"
LISZT = "subject-liszt-agent"
MOZART = "subject-mozart-service"
MOZARTS_OWNER = "subject-mozarts-owner-5e"
MOZART_USERNAME = "service-account-mozart"

RUNNING, SERIES, LEFT, AGENTS, OPENED, NAMESAKES, CLOSED, MOZARTS = (digit * 32 for digit in "12345678")

AT = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
ANNAS_PUSH_ADDRESS = "https://push.example/anna-device"
ANNAS_PUSH_KEYS = ("anna-p256dh-key", "anna-auth-key")
ANNAS_INVITATION = "invitation-to-liszt"
MOZARTS_INVITATION = "invitation-to-mozart"

# The seeded calls run out at AT.
BEFORE_THE_CALLS_RUN_OUT = AT - timedelta(minutes=1)
OWN_KINDS = (
    "account",
    "rule_set",
    "push_subscription",
    "auction_plan",
    "receipt",
    "chair",
    "chair_hold",
    "invitation",
)


def hers(**counted: int) -> dict[str, int]:
    """The counts of every kind that is a person's own, zeros where none is named."""
    return dict.fromkeys(OWN_KINDS, 0) | counted


ANNAS_KINDS = hers(account=1, rule_set=1, push_subscription=1, auction_plan=1, receipt=3, chair=3, chair_hold=1)
ANNAS_OTHERS = {
    ("chair", OthersAction.REDACT): 1,
    ("agent", OthersAction.REDACT): 1,
    ("game", OthersAction.REDACT): 2,
    ("receipt", OthersAction.REDACT): 1,
    ("table", OthersAction.REDACT): 3,
    ("invitation", OthersAction.REDACT): 1,
    ("invitation", OthersAction.END): 1,
    ("passed_in_hand", OthersAction.REDACT): 1,
}
MOZARTS_KINDS = hers(account=1, chair=1, invitation=1)
MOZARTS_OTHERS = {
    ("game", OthersAction.REDACT): 1,
    ("receipt", OthersAction.REDACT): 2,
    ("invitation", OthersAction.END): 1,
}


def own(counts: PersonCounts) -> dict[str, int]:
    assert sorted(each.kind for each in counts.kinds) == sorted(OWN_KINDS)
    return {each.kind: each.count for each in counts.kinds}


def of_others(counts: PersonCounts) -> dict[tuple[str, OthersAction], int]:
    listed = {(each.kind, each.action): each.count for each in counts.affects_others}
    assert len(listed) == len(counts.affects_others)
    return listed


def holdings_on(engine, *, now: datetime = BEFORE_THE_CALLS_RUN_OUT, tell_left=lambda _departed: None):
    """Skat's people holdings on the engine, their clock standing at `now`; `tell_left` hears what an erasure left."""
    return SkatPersonHoldings(engine, tell_left, now=lambda: now)


def census_of(engine, subject, now: datetime = BEFORE_THE_CALLS_RUN_OUT) -> PersonCounts:
    """What the dry run of the subject counts on the engine, its clock standing at `now`."""
    return holdings_on(engine, now=now).census(subject)


_NAMES = {ANNA: "Anna", BENEDIKT: "Benedikt", CLEOPATRA: "Cleopatra", NAMESAKE: "Anna"}
_AGENT_NAMES = {HAYDN: "Haydn", MOZART: "Mozart"}


def _taken(seat: int, account: str, *, owner: str | None = None, seated_at: int = 0, **chair) -> Chair:
    kind = OccupantKind.AGENT if account in _AGENT_NAMES else OccupantKind.PERSON
    name = _AGENT_NAMES.get(account) or _NAMES[account]
    occupant = Occupant(account, name, kind, owner, chair.pop("keep_days", None))
    return Chair(seat, occupant, seated_at=seated_at, **chair)


def _chairs(*taken: Chair) -> tuple[Chair, ...]:
    by_seat = {chair.seat: chair for chair in taken}
    return tuple(by_seat.get(seat, Chair(seat, None)) for seat in (1, 2, 3))


def _table(table_id: str, *taken: Chair, **fields):
    return a_table(table_id=TableId(table_id), version=2, chairs=_chairs(*taken), **fields)


def store_record(transaction, record, *, opener: str = "Cleopatra", played_at: datetime | None = None) -> None:
    """The table opened as `opener` with the chairs of the record and then saved as the record is."""
    transaction.add_table(replace(record, version=1), opener)
    transaction.save_table(record, played_at=played_at)


def _a_running_hand() -> Deal:
    return Deal(forehand=DECK[0:10], middlehand=DECK[10:20], rearhand=DECK[20:30], skat=DECK[30:32])


def _the_running_table():
    """Seat 2 deals, so Anna at seat 1 is middlehand, wins at 18 and declares; Cleopatra leads."""
    progress = replace(
        declared_herz_hand(),
        plays=(CardPlayed(Position.FOREHAND, DECK[0]), CardPlayed(Position.MIDDLEHAND, DECK[16])),
        words=(WordSaid(Position.REARHAND, Word.KONTRA, 0), WordSaid(Position.MIDDLEHAND, Word.RE, 1)),
        give_up=GiveUpAsked(Position.MIDDLEHAND, declined_by=Position.FOREHAND),
        abort_yes=frozenset({1, 2}),
        plans=frozenset({SeatPlan(1, BidLimit(24, PlanMode.ASK)), SeatPlan(2, JumpTo(30))}),
    )
    return _table(
        RUNNING,
        _taken(1, ANNA, turn_state=TurnStatement(None, True, AT), continues=True),
        _taken(2, BENEDIKT),
        _taken(3, CLEOPATRA),
        dealer=2,
        hand=_a_running_hand(),
        progress=progress,
    )


def _a_table_between_games():
    """Anna at seat 2 declared the first game, defended the Ramsch and sat in the hand all three passed in between
    them; Benedikt proposes to end the series and she agrees.
    """
    seated = (BENEDIKT, ANNA, CLEOPATRA)
    names = ("Benedikt", "Anna", "Cleopatra")
    cards = replace(a_game_cards(), put_away=tuple(SeatedCard(2, card) for card in DECK[30:32]))
    declared = replace(an_entry(seated), seat_names=names, declarer_seat=2, cards=cards)
    ramsch = replace(a_ramsch_entry(seat_accounts=seated), seat_names=names)
    passed_in = PassedInHand(seated, names, (OccupantKind.PERSON,) * 3, after_game=1)
    return _table(
        SERIES,
        _taken(1, BENEDIKT),
        _taken(2, ANNA, seated_at=5),
        _taken(3, CLEOPATRA),
        dealer=3,
        options=TableOptions(baguette=BaguetteOptions()),
        passed_in_hands=(passed_in,),
        game_list=(declared, ramsch),
        series=Series(12, 2, end_proposal=an_end_proposal(1, 2)),
    )


def _a_table_anna_left_in_the_hand():
    progress = HandProgress(
        seats_held=frozenset({SeatHeld(ANNA, 1)}), former_holders=frozenset({FormerHolder(1, "Anna")})
    )
    return _table(LEFT, _taken(2, BENEDIKT), _taken(3, CLEOPATRA), dealer=2, hand=_a_running_hand(), progress=progress)


def _a_table_the_namesake_left_in_the_hand():
    progress = HandProgress(
        seats_held=frozenset({SeatHeld(NAMESAKE, 1)}), former_holders=frozenset({FormerHolder(1, "Anna")})
    )
    return _table(NAMESAKES, _taken(2, BENEDIKT), progress=progress)


def _mozarts_table():
    entry = replace(
        an_entry((MOZART, BENEDIKT, CLEOPATRA)),
        seat_names=("Mozart", "Benedikt", "Cleopatra"),
        declarer_seat=2,
    )
    return _table(
        MOZARTS,
        _taken(1, MOZART, owner=MOZARTS_OWNER, keep_days=30),
        _taken(2, BENEDIKT),
        dealer=1,
        game_list=(entry,),
    )


def _seed_tables(transaction) -> None:
    store_record(transaction, _the_running_table(), opener="Anna", played_at=AT)
    store_record(transaction, _a_table_between_games(), played_at=AT)
    store_record(transaction, _a_table_anna_left_in_the_hand(), played_at=AT)
    store_record(transaction, _table(AGENTS, _taken(1, BENEDIKT), _taken(2, HAYDN, owner=ANNA)))
    store_record(transaction, _table(OPENED), opener="Anna")
    store_record(transaction, _a_table_the_namesake_left_in_the_hand(), opener="Anna")
    store_record(transaction, _table(CLOSED), opener="Anna")
    transaction.end_table(TableId(CLOSED), AT, Ending(EndReason.CLOSED, closed_by_name="Anna"))
    store_record(transaction, _mozarts_table(), played_at=AT)
    transaction.save_nudges(TableId(RUNNING), 3, Nudges(2, (1,), AT))
    transaction.save_nudges(TableId(RUNNING), 1, Nudges(2, (2,), AT))
    # Made at version 3 by an earlier sitter of seat 2: Anna sat down there at version 5.
    transaction.save_nudges(TableId(SERIES), 3, Nudges(3, (2,), AT))


def _seed_book(transaction) -> None:
    ended = EndedCall(inviter=ANNA, outcome=CallOutcome.BUSY, at=AT)
    transaction.save_book_entry(TableId(SERIES), BACH, BookEntry(epoch=4, ended_call=ended))
    to_liszt = open_invitation(TableId(AGENTS), ANNAS_INVITATION, AT, ANNA, BENEDIKT)
    transaction.save_book_entry(TableId(AGENTS), LISZT, BookEntry(epoch=1, invitation=to_liszt))
    to_mozart = open_invitation(TableId(OPENED), MOZARTS_INVITATION, AT, MOZARTS_OWNER, BENEDIKT)
    transaction.save_book_entry(TableId(OPENED), MOZART, BookEntry(epoch=3, invitation=to_mozart))


def _seed_receipts(transaction) -> None:
    def receipt(account, command_id, command, table_id, payload, refusal=None, holder=None):
        transaction.add_receipt(Receipt(account, command_id, command, payload, TableId(table_id), refusal, holder))

    receipt(ANNA, "a-1", CREATE_TABLE_COMMAND, RUNNING, "{}")
    receipt(ANNA, "a-2", SIT_DOWN_COMMAND, AGENTS, f"{AGENTS}:1", Refusal.SEAT_TAKEN, "Benedikt")
    receipt(ANNA, "a-3", SEND_AWAY_COMMAND, AGENTS, f"{AGENTS}:{HAYDN}")
    receipt(BENEDIKT, "b-1", SIT_DOWN_COMMAND, RUNNING, f"{RUNNING}:1", Refusal.SEAT_TAKEN, "Anna")
    receipt(BENEDIKT, "b-2", SEND_AWAY_COMMAND, RUNNING, f"{RUNNING}:{MOZART}", Refusal.NOT_SEATED)
    receipt(BENEDIKT, "b-3", SIT_DOWN_COMMAND, AGENTS, f"{AGENTS}:3")
    receipt(BENEDIKT, "b-4", SIT_DOWN_COMMAND, MOZARTS, f"{MOZARTS}:1", Refusal.SEAT_TAKEN, "Mozart")
    receipt(NAMESAKE, "n-1", CREATE_TABLE_COMMAND, NAMESAKES, "{}")


def _seed_beside_the_tables(engine) -> None:
    """The accounts, the rule sets, the push subscriptions, the chair hold and the statements an earlier sitter
    left on a chair another account took without naming their columns.
    """
    with engine.begin() as connection:
        accounts = PostgresAccounts(connection)
        for subject, username, kind in (
            (ANNA, "Anna", AccountKind.PERSON),
            (BENEDIKT, "Benedikt", AccountKind.PERSON),
            (CLEOPATRA, "Cleopatra", AccountKind.PERSON),
            (MOZART, MOZART_USERNAME, AccountKind.AGENT),
        ):
            accounts.create_for_subject(subject, username, "user", kind)
    with PostgresRuleSets(engine).begin() as rule_sets:
        options = TableOptions(show_running_points=True)
        rule_sets.add(RuleSet(RuleSetId("a" * 32), ANNA, "Annas Runde", options))
        rule_sets.add(RuleSet(RuleSetId("b" * 32), BENEDIKT, "Benedikts Runde", options))
    push = PostgresWebPushSubscriptions(engine)
    p256dh, auth = ANNAS_PUSH_KEYS
    push.store(ANNA, endpoint=ANNAS_PUSH_ADDRESS, p256dh=p256dh, auth=auth, language="de")
    push.store(BENEDIKT, endpoint="https://push.example/benedikt-device", p256dh="b-p", auth="b-a", language="en")
    with engine.begin() as connection:
        connection.execute(update(web_push_subscriptions).values(stored_at=AT))
        connection.execute(insert(chair_holds).values(table_id=RUNNING, account_id=ANNA, due_at=AT))
        connection.execute(
            update(chairs)
            .where(chairs.c.table_id == AGENTS, chairs.c.seat == 1)
            .values(
                turn_state_account=ANNA,
                turn_state_stopped=StopOutcome.BUDGET_SPENT,
                turn_state_thinking=False,
                turn_state_at=AT,
                continue_account=ANNA,
                keep_account=ANNA,
                keep_days=7,
            )
        )


HERS_ONLY = "9" * 32


def a_table_holding_only_a_game_of_hers(*, series: Series | None = None):
    """A table at which the only trace of Anna is a finished game: Benedikt and Cleopatra sit at it."""
    entry = replace(an_entry((ANNA, BENEDIKT, CLEOPATRA)), seat_names=("Anna", "Benedikt", "Cleopatra"))
    return _table(HERS_ONLY, _taken(2, BENEDIKT), _taken(3, CLEOPATRA), dealer=1, game_list=(entry,), series=series)


def seed_a_running_hand(engine) -> None:
    """Anna's account and the table whose running hand she declared, alone."""
    with engine.begin() as connection:
        PostgresAccounts(connection).create_for_subject(ANNA, "Anna", "user", AccountKind.PERSON)
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, _the_running_table(), opener="Anna", played_at=AT)


@contextmanager
def scene_of_a_running_hand(template):
    """A database of its own with the running hand in it, its reader's engine and another for who ends the hand."""
    with created_database(template) as url:
        engine, writer = create_store_engine(url), create_store_engine(url)
        seed_a_running_hand(engine)
        try:
            yield engine, writer
        finally:
            engine.dispose()
            writer.dispose()


def seed_an_ended_table_she_opened(engine) -> None:
    """Anna's account, her receipt of opening a table, and that table closed by another: it stores no name of hers."""
    record = a_table()
    with engine.begin() as connection:
        PostgresAccounts(connection).create_for_subject(ANNA, "Anna", "user", AccountKind.PERSON)
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, record, opener="Anna")
        transaction.add_receipt(Receipt(ANNA, "a-1", CREATE_TABLE_COMMAND, "{}", record.id))
        transaction.end_table(record.id, AT, Ending(EndReason.CLOSED, closed_by_name="Benedikt"))


def end_the_running_hand(engine) -> None:
    """The running hand ends as its last card does: its cards and steps go and its game joins the list."""
    seats = (ANNA, BENEDIKT, CLEOPATRA)
    entry = replace(an_entry(seats), seat_names=("Anna", "Benedikt", "Cleopatra"))
    with PostgresTableTransactions(engine).begin() as transaction:
        running = transaction.locked_table(TableId(RUNNING))
        finished = replace(running, version=running.version + 1, hand=None, progress=HandProgress(), game_list=(entry,))
        transaction.save_table(finished, played_at=AT)


def seed_people(engine) -> None:
    with PostgresTableTransactions(engine).begin() as transaction:
        _seed_tables(transaction)
        _seed_book(transaction)
        _seed_receipts(transaction)
    _seed_beside_the_tables(engine)
