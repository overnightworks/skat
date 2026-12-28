"""The store of a hand before the hand log: the step tables and the hand columns of `tables`, as the release before the
hand log writes them into a database at an old revision.

The writer reflects those tables from the database it writes, because the release that drops them is the one that
deletes their definitions.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import MetaData, delete, insert, text, update
from sqlalchemy.schema import CreateColumn

from skat.engine.bidding import Bid
from skat.engine.declaration import PutBack, TakeSkat
from skat.engine.schieberamsch import DeclareGrandHand, Push, Take
from skat.store.game_list import game_list
from skat.store.hand_log import hand_steps, hands
from skat.store.migrate import migrate
from skat.store.schema import (
    ANNOUNCEMENT_TEXT,
    GAME_TEXT,
    POSITION_TEXT,
    RANK_TEXT,
    SUIT_TEXT,
    chairs,
    rule_sets,
    series,
    tables,
)
from skat.table.auction import action_of
from skat.table.member_view import act_traces

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy import Column
    from sqlalchemy.engine import Engine

    from skat.engine.bidding import AuctionStep
    from skat.engine.cards import Card
    from skat.engine.declaration import DeclaringStep
    from skat.engine.kontra import WordSaid
    from skat.engine.tricks import CardPlayed
    from skat.table.records import HandProgress, PushingStep, TableRecord

STANDING_COLUMNS = (
    "give_up_asked_by",
    "give_up_declined_by",
    "give_up_claim",
    "give_up_agreed_by",
    "give_up_open",
    "shortening_refused_by",
    "played_open",
    "abort_yes_seats",
)


class DeclaringStepAction(StrEnum):
    TAKE = "take"
    PUT_BACK = "put-back"
    DECLARE = "declare"


class PushingStepAction(StrEnum):
    TAKE = "take"
    PUT_BACK = "put-back"
    PUSH = "push"
    GRAND_HAND = "grand-hand"


def _two_cards(cards: tuple[Card, ...]) -> dict[str, object]:
    first, second = cards
    return {
        "first_suit": SUIT_TEXT[first.suit],
        "first_rank": RANK_TEXT[first.rank],
        "second_suit": SUIT_TEXT[second.suit],
        "second_rank": RANK_TEXT[second.rank],
    }


def _auction_columns(step: AuctionStep) -> dict[str, object]:
    return {
        "position": POSITION_TEXT[step.position],
        "action": action_of(step).value,
        "value": step.value if isinstance(step, Bid) else None,
    }


def _pushing_columns(step: PushingStep) -> dict[str, object]:
    position = {"position": POSITION_TEXT[step.position]}
    if isinstance(step, Take):
        return {**position, "action": PushingStepAction.TAKE.value}
    if isinstance(step, Push):
        return {**position, "action": PushingStepAction.PUSH.value}
    if isinstance(step, DeclareGrandHand):
        return {**position, "action": PushingStepAction.GRAND_HAND.value}
    return {**position, "action": PushingStepAction.PUT_BACK.value, **_two_cards(step.cards)}


def _declaring_columns(step: DeclaringStep) -> dict[str, object]:
    if isinstance(step, TakeSkat):
        return {"action": DeclaringStepAction.TAKE.value}
    if isinstance(step, PutBack):
        return {"action": DeclaringStepAction.PUT_BACK.value, **_two_cards(step.cards)}
    return {
        "action": DeclaringStepAction.DECLARE.value,
        "game": GAME_TEXT[step.kind],
        "hand": step.hand,
        "ouvert": step.ouvert,
        "announcement": ANNOUNCEMENT_TEXT[step.announcement],
    }


def _play_columns(play: CardPlayed) -> dict[str, object]:
    return {
        "position": POSITION_TEXT[play.position],
        "suit": SUIT_TEXT[play.card.suit],
        "rank": RANK_TEXT[play.card.rank],
    }


def _word_columns(said: WordSaid) -> dict[str, object]:
    return {"position": POSITION_TEXT[said.position], "word": said.word.value, "cards_before": said.cards_before}


_WRITERS: tuple[tuple[str, Callable[[HandProgress], tuple[object, ...]], Callable[..., dict[str, object]]], ...] = (
    ("auction_actions", lambda progress: progress.auction, _auction_columns),
    ("declaring_steps", lambda progress: progress.declaring, _declaring_columns),
    ("pushing_steps", lambda progress: progress.pushing, _pushing_columns),
    ("played_cards", lambda progress: progress.plays, _play_columns),
    ("kontra_words", lambda progress: progress.words, _word_columns),
)


def allow_saves_without_a_stamp(engine: Engine) -> None:
    """The `hands` column of an old revision made to take the hand log of this release, which writes no stamp."""
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE hands ALTER COLUMN stamp_version DROP NOT NULL"))


NEWER_COLUMNS = (
    series.c.give_up_refusing_costs_schneider,
    rule_sets.c.give_up_refusing_costs_schneider,
    series.c.baguette_penalty,
    rule_sets.c.baguette_penalty,
    hands.c.give_up_offer,
    hands.c.give_up_demanded,
    game_list.c.demanded,
    tables.c.waiting_since,
    tables.c.ask_due_at,
    chairs.c.nudge_version,
    chairs.c.nudge_seats,
    chairs.c.nudged_at,
)


def allow_saves_of_a_newer_store(engine: Engine) -> None:
    """The tables of an old revision made to take the saves of this release, which write the columns the migrations
    after the old revision add; `migrate_after_saves` takes them away again before those migrations add them.
    """
    add_columns(engine, NEWER_COLUMNS)


def add_columns(engine: Engine, columns: tuple[Column, ...]) -> None:
    """The tables of an old revision given columns of this release, so this release reads and writes them."""
    with engine.begin() as connection:
        for column in columns:
            definition = CreateColumn(column).compile(dialect=engine.dialect)
            connection.execute(text(f"ALTER TABLE {column.table.name} ADD COLUMN {definition}"))  # noqa: S608 - the schema's columns


def migrate_after_saves(engine: Engine) -> None:
    """The migrate of a database that `allow_saves_of_a_newer_store` made take saves: the extra columns go, so
    the migrations add them as the release before would find them missing.
    """
    with engine.begin() as connection:
        for column in NEWER_COLUMNS:
            connection.execute(text(f"ALTER TABLE {column.table.name} DROP COLUMN {column.name}"))  # noqa: S608 - the schema's columns
    migrate(engine)


def stamped(engine: Engine, table: TableRecord, stamp: str) -> None:
    """The table's `hands` row as a release leaves it: stamped with the table's version for "current", with a version
    below it for "stale", and not there for "missing". The hand log of this release stamps nothing, so the stamp is set
    here, on a database that still holds the column as the old revision defines it.
    """
    table_id = table.id.value
    with engine.begin() as connection:
        if stamp == "missing":
            connection.execute(delete(hand_steps).where(hand_steps.c.table_id == table_id))
            connection.execute(delete(hands).where(hands.c.table_id == table_id))
            return
        version = table.version if stamp == "current" else table.version - 1
        connection.execute(
            text("UPDATE hands SET stamp_version = :version WHERE table_id = :table_id"),
            {"version": version, "table_id": table_id},
        )


def written_by_the_release_before(engine: Engine, table: TableRecord, *, stamp: str) -> None:
    """The hand of `table`, which a save wrote into the hand log, as the release before the hand log leaves it: in the
    step tables and the table row, with the hand log stamped as `stamped` says; a stale log keeps the deal alone.
    """
    table_id = table.id.value
    old_store = MetaData()
    old_store.reflect(engine, only=[*(name for name, _, _ in _WRITERS), "tables"])
    standing = {name: hands.c[name] for name in STANDING_COLUMNS} | {"hand_aborted": hands.c.aborted}
    by_number = {str(seq): each for seq, each in act_traces(table).items()}
    with engine.begin() as connection:
        for name, steps_of, columns_of in _WRITERS:
            for ordinal, step in enumerate(steps_of(table.progress), start=1):
                connection.execute(
                    insert(old_store.tables[name]).values(table_id=table_id, ordinal=ordinal, **columns_of(step))
                )
        old_table = old_store.tables["tables"]
        connection.execute(
            update(old_table).where(old_table.c.id == table_id, hands.c.table_id == old_table.c.id).values(**standing)
        )
        connection.execute(
            update(old_table).where(old_table.c.id == table_id).values(act_traceparents=by_number or None)
        )
        if stamp == "stale":
            connection.execute(delete(hand_steps).where(hand_steps.c.table_id == table_id, hand_steps.c.ordinal > 1))
    stamped(engine, table, stamp)
