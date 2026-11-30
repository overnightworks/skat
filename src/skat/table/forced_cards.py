"""The runner of the forced card: the one place that plays the only legal card of an agent's chair.

An agent cannot choose between one card, so the table plays it in the same decision that made the agent's turn: after
a card, a declaration, a word, an answer or a sit. A person's chair waits, and so does every chair while a request
waits for its answer or the hand waits for a sitter. The first card, the only one that waits for a Kontra word, always
has a choice. The card is a card of the record like any other, so the agent's window tells it as its own line. It
sits above the rules of the table and its playing, which know no forced card.
"""

from typing import TYPE_CHECKING

from skat.engine.deal import seats_from
from skat.table.hand_state import game_of
from skat.table.playing import decide_card_of, legal_cards_of
from skat.table.rules import hand_runs, waiting_seat_of

if TYPE_CHECKING:
    from skat.engine.cards import Card
    from skat.engine.deal import Position
    from skat.table.records import Decision, TableRecord


def _forced_card(table: TableRecord) -> tuple[Position, Card] | None:
    """The position of the agent on turn and its only legal card; None when nobody is forced: no game in play, the hand
    waiting for a sitter, a request open, a person on turn or an agent with a choice.
    """
    if table.dealer is None or not hand_runs(table) or waiting_seat_of(table) is not None:
        return None
    state = game_of(table)
    if state is None or table.progress.give_up is not None:
        return None
    chair = next(each for each in table.chairs if each.seat == seats_from(table.dealer)[state.turn])
    if chair.occupant is None or not chair.occupant.is_agent:
        return None
    legal = legal_cards_of(state, frozenset({state.turn}))
    return (state.turn, legal[0]) if len(legal) == 1 else None


def run_forced_cards(decision: Decision) -> Decision:
    """The decision once the agents' forced cards were played, one after the other to the end of the hand when each
    makes the next agent's turn; a refusal stays as it is, and each card shortens the hand, so the loop ends.
    """
    while decision.refusal is None and (forced := _forced_card(decision.table)) is not None:
        played = decide_card_of(decision.table, *forced)
        assert played.refusal is None  # noqa: S101 - the only legal card of the seat on turn is never refused
        decision = played
    return decision
