"""Whether the table waits for the viewer's seat to act, decided from the viewer's own view so that the view and the
decision cannot disagree. A running hand waits for the seat on turn, unless the first card waits for the words of other
seats alone, and, while the declarer's give-up or shortening is asked, for the opponent who has not answered, and for
each seat with a Kontra word open that it has not answered with no word, play never waiting for it, unless a chair of
the hand is open: then it waits for a sitter and for no seat. While an opponent's give-up is asked it waits for his
partner alone, and while his wrong open play or his give-up as an offer is asked it waits for the declarer alone.
Between hands it waits for each seat that has not continued, and for each that has not answered a proposal to end
the series early.

`awaited_seats` names those seats for any viewer; `awaits_you` adds the viewer's own open Kontra word, which no other
viewer's view holds. `answerer_seats` is the one decision of who answers a give-up, a shortening, a wrong open play or
an offer, which the hand's view carries and the clients read.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

from skat.engine.deal import SEATS

if TYPE_CHECKING:
    from skat.table.views import HandView, TableView

__all__ = ["WaitingCase", "answerer_seats", "awaited_seats", "awaits_you", "turn_seat_of", "waiting_case"]


class WaitingCase(StrEnum):
    """Why the table waits for the viewer's seat; the value is the name clients read."""

    TURN = "turn"
    GIVE_UP = "give_up"
    KONTRA = "kontra"
    END_PROPOSAL = "end_proposal"
    RESULT = "result"
    SERIES_END = "series_end"


def turn_seat_of(hand: HandView | None) -> int | None:
    """The seat on turn: the playing turn while a game is played, the declarer while he declares, the seat of a
    Ramsch's stage, else the auction's.
    """
    if hand is None:
        return None
    if hand.playing is not None:
        return hand.playing.turn_seat
    if hand.declaring is not None:
        return hand.declaring.declarer_seat
    if hand.pushing is not None:
        return hand.pushing.turn_seat
    return hand.auction.turn_seat


def answerer_seats(*, asking_seat: int, declarer_seat: int, declarer_answers: bool) -> tuple[int, ...]:
    """The seats that answer a request, in seat order: both opponents answer the declarer's give-up or shortening, the
    declarer alone answers an opponent's wrong open play or his give-up offered to him, and the partner alone answers
    an opponent's give-up that needs his yes first.
    """
    if asking_seat == declarer_seat:
        return tuple(seat for seat in SEATS if seat != declarer_seat)
    if declarer_answers:
        return (declarer_seat,)
    return tuple(seat for seat in SEATS if seat not in (asking_seat, declarer_seat))


def awaits_you(view: TableView) -> bool:
    """True when the viewer holds a chair and the table waits for its act."""
    return waiting_case(view) is not None


def awaited_seats(view: TableView) -> frozenset[int]:
    """The seats with a sitter that the table waits for, the same for every viewer: a Kontra word is held only by
    its own seat's view, so the seats that owe a word are not named here, and while the first card waits for the
    words of other seats alone the leader, whose card is refused, is not named either.
    """
    return frozenset(
        chair.seat
        for chair in view.chairs
        if chair.occupant_name is not None and _case_of_a_seat(view, chair.seat, chair.ready) is not None
    )


def waiting_case(view: TableView) -> WaitingCase | None:
    """The first case that holds for the viewer's chair, in the order the cases are tested; None when none holds."""
    own = next((chair for chair in view.chairs if chair.is_mine), None)
    if own is None:
        return None
    case = _case_of_a_seat(view, own.seat, own.ready)
    if case is None and _own_kontra_word_waits(view):
        return WaitingCase.KONTRA
    return case


def _case_of_a_seat(view: TableView, seat: int, ready: bool) -> WaitingCase | None:
    if view.hand is not None:
        return None if view.hand.waiting_seat is not None else _case_in_the_hand(view, view.hand, seat)
    return _case_between_hands(view, seat, ready)


def _case_in_the_hand(view: TableView, hand: HandView, seat: int) -> WaitingCase | None:
    answering_seats = _seats_awaited_for_an_opponents_request(hand)
    if answering_seats is not None:
        return WaitingCase.GIVE_UP if seat in answering_seats else None
    if turn_seat_of(hand) == seat and not _first_card_waits_for_other_seats(hand, seat):
        return WaitingCase.TURN
    return WaitingCase.GIVE_UP if _give_up_waits_for(view, seat) else None


def _first_card_waits_for_other_seats(hand: HandView, seat: int) -> bool:
    """True while the hand's first card waits for words and `seat` owes none of them: its card is refused, so the
    table waits for no act of it.
    """
    kontra = None if hand.playing is None else hand.playing.kontra
    return kontra is not None and bool(kontra.first_card_waits_on) and seat not in kontra.first_card_waits_on


def _own_kontra_word_waits(view: TableView) -> bool:
    hand = view.hand
    if hand is None or hand.waiting_seat is not None or _seats_awaited_for_an_opponents_request(hand) is not None:
        return False
    kontra = None if hand.playing is None else hand.playing.kontra
    return kontra is not None and kontra.my_word is not None and not kontra.my_word_answered


def _case_between_hands(view: TableView, seat: int, ready: bool) -> WaitingCase | None:
    if _proposal_waits_for(view, seat):
        return WaitingCase.END_PROPOSAL
    if ready:
        return None
    if view.series is not None and view.series.over:
        return WaitingCase.SERIES_END
    return WaitingCase.RESULT if view.result is not None else None


def _seats_awaited_for_an_opponents_request(hand: HandView) -> tuple[int, ...] | None:
    """The seats that answer while an opponent's give-up, wrong open play or offer stands, else None."""
    playing, declaring = hand.playing, hand.declaring
    if playing is None or declaring is None:
        return None
    if playing.open_play_seat is not None:
        return playing.answerer_seats
    asked = playing.give_up
    return None if asked is None or asked.asking_seat == declaring.declarer_seat else playing.answerer_seats


def _give_up_waits_for(view: TableView, seat: int) -> bool:
    playing = None if view.hand is None else view.hand.playing
    if playing is None:
        return False
    if playing.shortening is not None:
        return seat in playing.answerer_seats and seat != playing.shortening.agreed_seat
    asked = playing.give_up
    return asked is not None and seat in playing.answerer_seats and seat != asked.declined_seat


def _proposal_waits_for(view: TableView, seat: int) -> bool:
    proposal = None if view.series is None else view.series.end_proposal
    return proposal is not None and seat not in proposal.agreed
