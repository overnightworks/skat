from dataclasses import dataclass
from enum import StrEnum
from itertools import takewhile
from typing import TYPE_CHECKING, Final

from skat.engine.cards import DECK
from skat.engine.declaration import Announcement
from skat.engine.games import NULL_VALUES, GameKind, NullLevels, Trump
from skat.engine.tricks import Ending

if TYPE_CHECKING:
    from collections.abc import Collection

    from skat.engine.cards import Card
    from skat.engine.declaration import Declaration
    from skat.engine.tricks import PlayedOut


@dataclass(frozen=True)
class Matadors:
    """„Mit n“ (the declarer holds the top trumps) or „ohne n“ (he lacks them)."""

    mit: bool
    count: int


@dataclass(frozen=True)
class Valuation:
    """The game's value: the matadors are empty for Null, which has a fixed value.

    Schneider and Schwarz are the levels the value counts, whichever side suffered them and whether announced or
    reached; both are false in Null.
    """

    won: bool
    matadors: Matadors | None
    value: int
    schneider: bool
    schwarz: bool


def matadors(twelve: Collection[Card], kind: GameKind) -> Matadors | None:
    """The run of top trumps held, or missing, counted over the ten cards plus the skat."""
    if kind is GameKind.NULL:
        return None
    trumps = sorted((card for card in DECK if kind.playing_suit(card) is Trump.TRUMP), key=kind.strength, reverse=True)
    mit = trumps[0] in twelve
    return Matadors(mit=mit, count=len(list(takewhile(lambda card: (card in twelve) is mit, trumps))))


class Level(StrEnum):
    """One step of the game value, in the order the rules count them."""

    SPIEL = "spiel"
    HAND = "hand"
    SCHNEIDER = "schneider"
    SCHNEIDER_ANNOUNCED = "schneider_announced"
    SCHWARZ = "schwarz"
    SCHWARZ_ANNOUNCED = "schwarz_announced"
    OUVERT = "ouvert"


def _suffered(played: PlayedOut) -> tuple[bool, bool]:
    """Schneider and Schwarz as the losing side suffered them or the declarer announced them.

    A given-up game counts only the announced ones: no cards were played to reach more.
    """
    if played.ending is Ending.GIVEN_UP:
        schneider, schwarz = False, False
    elif played.won_by_play:
        schneider, schwarz = played.opponents_schneider, played.opponents_schwarz
    else:
        schneider, schwarz = played.declarer_schneider, played.declarer_schwarz
    return (
        schneider or played.announcement is not Announcement.NONE,
        schwarz or played.announcement is Announcement.SCHWARZ,
    )


def levels_of(
    declaration: Declaration,
    *,
    schneider: bool,
    schwarz: bool,
    announcement: Announcement | None = None,
) -> tuple[Level, ...]:
    """The levels a suit or Grand game counts, the announcement being the declaration's unless the level in force is
    given; Null has none.
    """
    if declaration.null_levels is not None:
        return ()
    announced = declaration.announcement if announcement is None else announcement
    counted = (
        (Level.SPIEL, True),
        (Level.HAND, declaration.hand),
        (Level.SCHNEIDER, schneider),
        (Level.SCHNEIDER_ANNOUNCED, announced is not Announcement.NONE),
        (Level.SCHWARZ, schwarz),
        (Level.SCHWARZ_ANNOUNCED, announced is Announcement.SCHWARZ),
        (Level.OUVERT, declaration.ouvert),
    )
    return tuple(level for level, reached in counted if reached)


@dataclass(frozen=True)
class Breakdown:
    """What a game value is made of besides the matadors: its base value and its levels; Null has neither."""

    base_value: int | None
    levels: tuple[Level, ...]
    multiplier: int | None


def breakdown_of(
    declaration: Declaration,
    held: Matadors | None,
    *,
    schneider: bool,
    schwarz: bool,
    announcement: Announcement,
) -> Breakdown:
    """The breakdown of what a list entry stores: the declaration, matadors, Schneider and Schwarz, and the level in
    force, which the declaration's announcement or the declarer's refusals of a give-up make.
    """
    levels = levels_of(declaration, schneider=schneider, schwarz=schwarz, announcement=announcement)
    return Breakdown(
        base_value=declaration.kind.base_value,
        levels=levels,
        multiplier=None if held is None else multiplier_of(held.count, levels),
    )


def multiplier_of(matador_count: int, levels: tuple[Level, ...]) -> int:
    """The matadors plus the counted levels, which the base value multiplies."""
    return matador_count + len(levels)


def value_reached_by_levels(matador_count: int, levels: tuple[Level, ...], base_value: int) -> int:
    """The one value formula: the matadors and the levels, multiplied by the base value."""
    return multiplier_of(matador_count, levels) * base_value


@dataclass(frozen=True)
class HandValue:
    """A game and the value a hand reaches in it."""

    kind: GameKind
    value: int


def game_values(hand: Collection[Card]) -> tuple[HandValue, ...]:
    """What each game is worth with the hand's own matadors and no level above the game, one entry per game in rising
    order, of two games worth the same the one of the lower base value first. Null is worth its plain 23: Hand and
    Ouvert are declared, not reached by the cards.
    """
    reached: list[tuple[int, int, GameKind]] = []
    for kind in GameKind:
        held, base = matadors(hand, kind), kind.base_value
        if held is None or base is None:
            reached.append((NULL_VALUES[NullLevels(hand=False, ouvert=False)], 0, kind))
        else:
            reached.append((value_reached_by_levels(held.count, (Level.SPIEL,), base), base, kind))
    return tuple(HandValue(kind, value) for value, _, kind in sorted(reached, key=lambda each: each[:2]))


_LEVEL_STEPS: Final = ((False, False), (True, False), (True, True))  # schneider, schwarz


def _steps_from(*announcements: Announcement) -> tuple[tuple[bool, bool], ...]:
    return _LEVEL_STEPS[max(each.rank for each in announcements) :]


def announcement_reached(announcement: Announcement, played: PlayedOut) -> bool:
    """Whether the opponents' tricks and points still allow the level, which is the game's fixed 30-point boundary."""
    if announcement is Announcement.NONE:
        return True
    if announcement is Announcement.SCHNEIDER:
        return played.opponents_schneider
    return played.opponents_schwarz


def _matadors_and_base(played: PlayedOut, declaration: Declaration) -> tuple[Matadors, int]:
    held = matadors((*played.declared.hand, *played.declared.skat), declaration.kind)
    base = declaration.kind.base_value
    assert held is not None  # noqa: S101 - narrows the type; Null is valued before this
    assert base is not None  # noqa: S101 - narrows the type; Null is valued before this
    return held, base


def _won_at(played: PlayedOut, declaration: Declaration, step: tuple[bool, bool]) -> Valuation:
    held, base = _matadors_and_base(played, declaration)
    schneider, schwarz = step
    levels = levels_of(declaration, schneider=schneider, schwarz=schwarz, announcement=played.announcement)
    value = value_reached_by_levels(held.count, levels, base)
    return Valuation(won=True, matadors=held, value=value, schneider=schneider, schwarz=schwarz)


def _conceded_valuation(played: PlayedOut, bid: int, declaration: Declaration) -> Valuation:
    """The declared game with the cheapest levels that meet the bid: declared, then Schneider, then Schwarz too."""
    *cheaper, dearest = _steps_from(played.announcement)
    for step in cheaper:
        valuation = _won_at(played, declaration, step)
        if valuation.value >= bid:
            return valuation
    return _won_at(played, declaration, dearest)


def value_of(played: PlayedOut, bid: int | None = None) -> Valuation:
    """The game's valuation; a conceded game is valued by declaration and bid, so only it needs the bid."""
    declaration = played.declared.declaration
    assert declaration is not None  # noqa: S101 - narrows the type; a played-out game is declared
    null_levels = declaration.null_levels
    if null_levels is not None:
        return Valuation(
            won=played.won_by_play,
            matadors=None,
            value=NULL_VALUES[null_levels],
            schneider=False,
            schwarz=False,
        )
    if played.ending is Ending.CONCEDED:
        assert bid is not None  # noqa: S101 - narrows the type; a conceded game is valued against its bid
        return _conceded_valuation(played, bid, declaration)
    if played.ending is Ending.SHORTENED:
        return _won_at(played, declaration, _steps_from(played.announcement, played.claimed)[0])
    held, base = _matadors_and_base(played, declaration)
    schneider, schwarz = _suffered(played)
    levels = levels_of(declaration, schneider=schneider, schwarz=schwarz, announcement=played.announcement)
    return Valuation(
        won=played.won_by_play and announcement_reached(played.announcement, played),
        matadors=held,
        value=value_reached_by_levels(held.count, levels, base),
        schneider=schneider,
        schwarz=schwarz,
    )
