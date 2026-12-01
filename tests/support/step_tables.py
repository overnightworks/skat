"""The store of a hand before the hand log: the step tables and the hand columns of `tables`, as the release before the
hand log writes them, and the drop of both that a later release makes.

The writer here is that release's own, kept as the old store's one writer until the release that drops the step tables
removes it with them.
"""

from typing import TYPE_CHECKING

from sqlalchemy import delete, insert, text, update

from skat.engine.bidding import Bid
from skat.engine.declaration import PutBack, TakeSkat
from skat.engine.schieberamsch import DeclareGrandHand, Push, Take
from skat.store.hand_log import hand_steps, hands, standing_values
from skat.store.schema import (
    ANNOUNCEMENT_TEXT,
    GAME_TEXT,
    POSITION_TEXT,
    RANK_TEXT,
    SUIT_TEXT,
    DeclaringStepAction,
    PushingStepAction,
    auction_actions,
    declaring_steps,
    kontra_words,
    played_cards,
    pushing_steps,
    tables,
)
from skat.table.auction import action_of
from skat.table.member_view import act_traces

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy import Table
    from sqlalchemy.engine import Connection, Engine

    from skat.engine.bidding import AuctionStep
    from skat.engine.cards import Card
    from skat.engine.declaration import DeclaringStep
    from skat.engine.kontra import WordSaid
    from skat.engine.tricks import CardPlayed
    from skat.table.records import HandProgress, PushingStep, TableRecord

STEP_TABLES = ("auction_actions", "declaring_steps", "pushing_steps", "played_cards", "kontra_words")
HAND_COLUMNS = (
    "give_up_asked_by",
    "give_up_declined_by",
    "give_up_claim",
    "give_up_agreed_by",
    "give_up_open",
    "shortening_refused_by",
    "played_open",
    "abort_yes_seats",
    "hand_aborted",
    "act_traceparents",
)
RELEASE_3_DROP = (
    f"DROP TABLE {', '.join(STEP_TABLES)}",
    f"ALTER TABLE tables DROP COLUMN {', DROP COLUMN '.join(HAND_COLUMNS)}",
)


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


_WRITERS: tuple[tuple[Table, Callable[[HandProgress], tuple[object, ...]], Callable[..., dict[str, object]]], ...] = (
    (auction_actions, lambda progress: progress.auction, _auction_columns),
    (declaring_steps, lambda progress: progress.declaring, _declaring_columns),
    (pushing_steps, lambda progress: progress.pushing, _pushing_columns),
    (played_cards, lambda progress: progress.plays, _play_columns),
    (kontra_words, lambda progress: progress.words, _word_columns),
)


def step_tables_written(connection: Connection, table: TableRecord) -> None:
    """The hand of `table` written by the release before the hand log into step tables that hold none of it yet: each
    step in the table of its sort, numbered from 1, and the standing state and the acts' traces in the table row.
    """
    table_id = table.id.value
    for rows, steps_of, columns_of in _WRITERS:
        for ordinal, step in enumerate(steps_of(table.progress), start=1):
            connection.execute(insert(rows).values(table_id=table_id, ordinal=ordinal, **columns_of(step)))
    standing = standing_values(table.progress)
    standing["hand_aborted"] = standing.pop("aborted")
    by_number = {str(seq): each for seq, each in act_traces(table).items()}
    connection.execute(
        update(tables).where(tables.c.id == table_id).values(**standing, act_traceparents=by_number or None)
    )


def written_by_the_release_before(engine: Engine, table: TableRecord, *, stamp: str) -> None:
    """The hand of `table`, which a save wrote, as the release before the hand log leaves it: in the step tables and the
    table row, and in the hand log as that release leaves it, which is `stamp`: "missing" for a table the release
    dealt on, "stale" for a hand a later release dealt and logged and the release before then moved on, which keeps
    the deal's log and a stamp below the table's version.
    """
    table_id = table.id.value
    with engine.begin() as connection:
        step_tables_written(connection, table)
        if stamp == "missing":
            connection.execute(delete(hand_steps).where(hand_steps.c.table_id == table_id))
            connection.execute(delete(hands).where(hands.c.table_id == table_id))
        else:
            connection.execute(delete(hand_steps).where(hand_steps.c.table_id == table_id, hand_steps.c.ordinal > 1))
            connection.execute(
                update(hands).where(hands.c.table_id == table_id).values(stamp_version=hands.c.stamp_version - 1)
            )


def dropped(engine: Engine) -> None:
    """The step tables and the hand columns of `tables` dropped, as the release after the switch drops them."""
    with engine.begin() as connection:
        for statement in RELEASE_3_DROP:
            connection.execute(text(statement))
