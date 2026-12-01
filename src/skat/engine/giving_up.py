from dataclasses import replace
from typing import TYPE_CHECKING

from skat.engine.declaration import Announcement
from skat.engine.score import settle
from skat.engine.tricks import (
    Ending,
    PlayedOut,
    Playing,
    PlayOutcome,
    PlayRefusal,
    declarer_takes_no_further_trick,
    next_announcement,
)
from skat.engine.value import announcement_reached

if TYPE_CHECKING:
    from skat.engine.deal import Position

_CARDS_HELD_AT_THE_SECOND_TRICK_START = 9


def _ended(state: Playing, ending: Ending) -> PlayedOut:
    return PlayedOut(state.declared, state.tricks, ending, demanded=state.demanded)


def _already_won(state: Playing) -> bool:
    return settle(_ended(state, Ending.DECLARER_THREW_DOWN), state.declared.bid).won


def _already_lost(state: Playing) -> bool:
    return not settle(_ended(state, Ending.OPPONENTS_THREW_DOWN), state.declared.bid).won


def _out_of_reach(state: Playing, claim: Announcement) -> bool:
    """Null has no levels to demand; elsewhere the opponents' tricks and points decide whether the level is reached."""
    if claim is not Announcement.NONE and not state.counts_card_points:
        return True
    return not announcement_reached(claim, _ended(state, Ending.OPPONENTS_THREW_DOWN))


def give_up(state: Playing, *, consented: bool = False, any_time: bool = False) -> PlayOutcome:
    """The declarer gives up his game: freely while he holds nine or ten cards, later only when an opponent agreed
    (ISkO 4.4.1 and 4.4.2), or freely at any time at a table whose special rule `any_time` says so.

    A game his tricks and the skat already win ends as won when it is given up with consent. Consent is asked first,
    so that a refusal without it never tells a declarer who did not see the skat whether his tricks and the skat
    reach 61.
    """
    if state.result is not None:
        return PlayOutcome(state, PlayRefusal.OVER)
    holds_nine = len(state.hands[state.declared.declarer]) >= _CARDS_HELD_AT_THE_SECOND_TRICK_START
    if not (consented or any_time or holds_nine):
        return PlayOutcome(state, PlayRefusal.NEEDS_CONSENT)
    if _already_won(state):
        return PlayOutcome(replace(state, result=_ended(state, Ending.DECIDED_WON)))
    return PlayOutcome(replace(state, result=_ended(state, Ending.GIVEN_UP)))


def _next_level_to_demand(state: Playing, *, refusing_costs_schneider: bool) -> Announcement | None:
    """The level a refusal would demand, one step above the one in force; none when the give-up is no offer."""
    level = next_announcement(state.announcement)
    if not refusing_costs_schneider or level is None or _already_lost(state) or _out_of_reach(state, level):
        return None
    return level


def give_up_is_an_offer(state: Playing, *, refusing_costs_schneider: bool = False) -> bool:
    """Whether the opponents' give-up is an offer, which a refusal answers with the next level, or ends the game.

    At a table whose special rule `refusing_costs_schneider` says so, it is one in a suit or Grand game not yet lost,
    whose next level the opponents' tricks and points still allow, the game already won included.
    """
    if state.result is not None:
        return False
    return _next_level_to_demand(state, refusing_costs_schneider=refusing_costs_schneider) is not None


def refuse_give_up(state: Playing, *, refusing_costs_schneider: bool = False) -> PlayOutcome:
    """The opponents refuse an offered give-up: the game goes on, and is won only at the next level.

    Where the give-up is no offer there is nothing to refuse, and the level is reported as out of reach.
    """
    if state.result is not None:
        return PlayOutcome(state, PlayRefusal.OVER)
    level = _next_level_to_demand(state, refusing_costs_schneider=refusing_costs_schneider)
    if level is None:
        return PlayOutcome(state, PlayRefusal.CLAIM_OUT_OF_REACH)
    return PlayOutcome(replace(state, demanded=level))


def throw_down(state: Playing, position: Position) -> PlayOutcome:
    """A side throws its cards down: the game ends, and what no completed trick holds counts for the other side."""
    if state.result is not None:
        return PlayOutcome(state, PlayRefusal.OVER)
    ending = Ending.DECLARER_THREW_DOWN if position is state.declared.declarer else Ending.OPPONENTS_THREW_DOWN
    return PlayOutcome(replace(state, result=_ended(state, ending)))


def opponent_gives_up(state: Playing) -> PlayOutcome:
    """An opponent gives up his side's defence: the game ends at once and binds his partner too (ISkO 4.4.3 with 4.1.3
    to 4.1.5); the engine asks no consent, a table whose special rule wants the partner's yes asks it first.

    A game already won for the declarer ends with his real result, one already lost for him with the opponents' points
    so far, and an undecided one is won by its declaration and bid.
    """
    if state.result is not None:
        return PlayOutcome(state, PlayRefusal.OVER)
    if _already_won(state):
        return PlayOutcome(replace(state, result=_ended(state, Ending.DECIDED_WON)))
    if _already_lost(state):
        return PlayOutcome(replace(state, result=_ended(state, Ending.DECIDED)))
    return PlayOutcome(replace(state, result=_ended(state, Ending.CONCEDED)))


def opponent_plays_open(state: Playing, position: Position) -> PlayOutcome:
    """An opponent plays open: if the declarer could take no further trick, the game ends and the rest goes to the
    opponents; otherwise the open play was wrong and the game ends as an opponent's give-up.
    """
    if state.result is not None:
        return PlayOutcome(state, PlayRefusal.OVER)
    if position is state.declared.declarer:
        return PlayOutcome(state, PlayRefusal.NOT_AN_OPPONENT)
    if declarer_takes_no_further_trick(state, position):
        return PlayOutcome(replace(state, result=_ended(state, Ending.REST_TO_OPPONENTS)))
    return opponent_gives_up(state)


def shorten(state: Playing, *, all_agreed: bool = False, claim: Announcement = Announcement.NONE) -> PlayOutcome:
    """The declarer shortens the game by showing his cards; it ends only when every opponent agreed.

    A level he demands that the opponents already put out of reach is refused before anyone is asked; in Null no level
    can be reached, so any demand there is. A game already lost for him stays lost, one already won keeps its real
    result unless he demands a level, and an undecided one is won by its declaration and the demanded level.
    """
    if state.result is not None:
        return PlayOutcome(state, PlayRefusal.OVER)
    if _out_of_reach(state, claim):
        return PlayOutcome(state, PlayRefusal.CLAIM_OUT_OF_REACH)
    if not all_agreed:
        return PlayOutcome(state, PlayRefusal.NEEDS_CONSENT)
    if _already_lost(state):
        return PlayOutcome(replace(state, result=_ended(state, Ending.DECIDED)))
    if claim is Announcement.NONE and _already_won(state):
        return PlayOutcome(replace(state, result=_ended(state, Ending.DECIDED_WON)))
    return PlayOutcome(
        replace(state, result=PlayedOut(state.declared, state.tricks, Ending.SHORTENED, claim, state.demanded))
    )
