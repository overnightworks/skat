"""The store of a hand before the hand log: the step tables and the hand columns of `tables`, as the release before the
hand log wrote them, and the drop of both that a later release makes.

The release before is no code any more, so its writing is told in SQL from the hand log a save wrote: each step's row
moves to the step table of its sort, and the standing state moves to the table row.
"""

import json
from typing import TYPE_CHECKING

from sqlalchemy import delete, text, update

from skat.store.hand_log import hand_steps, hands
from skat.table.member_view import act_traces

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine

    from skat.table.records import TableRecord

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

_CARDS = "first_suit, first_rank, second_suit, second_rank"
_COPIES = (
    "INSERT INTO auction_actions (table_id, ordinal, position, action, value)"
    " SELECT table_id, row_number() OVER (ORDER BY ordinal), position, kind, value FROM hand_steps"
    " WHERE table_id = :id AND kind IN ('bid', 'hold', 'pass', 'play')",
    f"INSERT INTO pushing_steps (table_id, ordinal, position, action, {_CARDS})"
    " SELECT table_id, row_number() OVER (ORDER BY ordinal), position,"
    " CASE kind WHEN 'stage-take' THEN 'take' WHEN 'stage-put' THEN 'put-back' WHEN 'stage-push' THEN 'push'"
    " ELSE 'grand-hand' END, suit, rank, second_suit, second_rank FROM hand_steps"
    " WHERE table_id = :id AND kind LIKE 'stage-%'",
    f"INSERT INTO declaring_steps (table_id, ordinal, action, {_CARDS}, game, hand, ouvert, announcement)"
    " SELECT table_id, row_number() OVER (ORDER BY ordinal), CASE kind WHEN 'take-skat' THEN 'take' ELSE kind END,"
    " suit, rank, second_suit, second_rank, game, hand, ouvert, announcement FROM hand_steps"
    " WHERE table_id = :id AND kind IN ('take-skat', 'put-back', 'declare')",
    "INSERT INTO played_cards (table_id, ordinal, position, suit, rank)"
    " SELECT table_id, row_number() OVER (ORDER BY ordinal), position, suit, rank FROM hand_steps"
    " WHERE table_id = :id AND kind = 'card'",
    "INSERT INTO kontra_words (table_id, ordinal, position, word, cards_before)"
    " SELECT said.table_id, row_number() OVER (ORDER BY said.ordinal), said.position, said.word,"
    " (SELECT count(*) FROM hand_steps card WHERE card.table_id = said.table_id AND card.kind = 'card'"
    " AND card.ordinal < said.ordinal) FROM hand_steps said WHERE said.table_id = :id AND said.kind = 'word'",
)
_STANDING = (
    "UPDATE tables SET give_up_asked_by = h.give_up_asked_by, give_up_declined_by = h.give_up_declined_by,"
    " give_up_claim = h.give_up_claim, give_up_agreed_by = h.give_up_agreed_by, give_up_open = h.give_up_open,"
    " shortening_refused_by = h.shortening_refused_by, played_open = h.played_open,"
    " abort_yes_seats = h.abort_yes_seats, hand_aborted = h.aborted, act_traceparents = CAST(:traces AS jsonb)"
    " FROM hands h WHERE h.table_id = tables.id AND tables.id = :id"
)


def written_by_the_release_before(engine: Engine, table: TableRecord, *, stamp: str) -> None:
    """The hand of `table`, which a save wrote, as the release before the hand log leaves it: in the step tables and the
    table row, and in the hand log as that release leaves it, which is `stamp`: "missing" for a table the release
    dealt on, "stale" for a log the release moved on.
    """
    table_id = table.id.value
    by_number = {str(seq): trace for seq, trace in act_traces(table).items()}
    traces = json.dumps(by_number) if by_number else None
    with engine.begin() as connection:
        for copy in _COPIES:
            connection.execute(text(copy), {"id": table_id})
        connection.execute(text(_STANDING), {"id": table_id, "traces": traces})
        connection.execute(delete(hand_steps).where(hand_steps.c.table_id == table_id))
        if stamp == "missing":
            connection.execute(delete(hands).where(hands.c.table_id == table_id))
        else:
            connection.execute(
                update(hands).where(hands.c.table_id == table_id).values(stamp_version=hands.c.stamp_version - 1)
            )


def dropped(engine: Engine) -> None:
    """The step tables and the hand columns of `tables` dropped, as the release after the switch drops them."""
    with engine.begin() as connection:
        for statement in RELEASE_3_DROP:
            connection.execute(text(statement))
