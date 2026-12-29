from dataclasses import dataclass, replace
from enum import Enum, StrEnum
from typing import TYPE_CHECKING, Final

from skat.engine.games import GameKind, NullLevels
from skat.engine.replay import replay_log

if TYPE_CHECKING:
    from skat.engine.bidding import Declared
    from skat.engine.cards import Card
    from skat.engine.deal import Deal, Position

SKAT_SIZE: Final = 2


class Announcement(Enum):
    NONE = "none"
    SCHNEIDER = "schneider"
    SCHWARZ = "schwarz"

    @property
    def rank(self) -> int:
        """The place in the order none, Schneider, Schwarz; the one rank of the announcements."""
        return tuple(Announcement).index(self)


class DeclarationRefusal(StrEnum):
    """Why an action changed nothing, in the order the reasons are checked."""

    ALREADY_DECLARED = "already-declared"
    OUT_OF_ORDER = "out-of-order"
    NOT_TWO_OF_THE_TWELVE = "not-two-of-the-twelve"
    LEVEL_NOT_ALLOWED_AFTER_PICK_UP = "level-not-allowed-after-pick-up"
    ANNOUNCEMENT_IN_NULL = "announcement-in-null"


@dataclass(frozen=True)
class Declaration:
    """The declared game; only `declare` builds it from a person's choice."""

    kind: GameKind
    hand: bool
    ouvert: bool
    announcement: Announcement

    def __post_init__(self) -> None:
        suit_or_grand = self.kind.counts_card_points
        if self.announcement is not Announcement.NONE and not (suit_or_grand and self.hand):
            message = "impossible declaration: an announcement needs a suit or Grand Hand game"
            raise ValueError(message)
        if suit_or_grand and self.ouvert and not (self.hand and self.announcement is Announcement.SCHWARZ):
            message = "impossible declaration: an ouvert suit or Grand game is a Hand game announced Schwarz"
            raise ValueError(message)

    @property
    def null_levels(self) -> NullLevels | None:
        """E2's key for the Null value; none for any other game."""
        if self.kind is not GameKind.NULL:
            return None
        return NullLevels(hand=self.hand, ouvert=self.ouvert)


class Stage(Enum):
    CHOOSING = "choosing"
    DISCARDING = "discarding"
    PICKED = "picked"
    DECLARED = "declared"


@dataclass(frozen=True)
class Declaring:
    """The step between the auction and the first lead; once declared it is the ended state."""

    declarer: Position
    bid: int
    hand: tuple[Card, ...]
    skat: tuple[Card, ...]
    stage: Stage
    declaration: Declaration | None

    @classmethod
    def start(cls, auction_result: Declared, deal: Deal) -> Declaring:
        return cls(
            declarer=auction_result.declarer,
            bid=auction_result.value,
            hand=deal.hands[auction_result.declarer],
            skat=deal.skat,
            stage=Stage.CHOOSING,
            declaration=None,
        )


@dataclass(frozen=True)
class DeclarationOutcome:
    """The state after an action; a refusal leaves it as it was."""

    state: Declaring
    refusal: DeclarationRefusal | None = None


def _refuse(state: Declaring, reason: DeclarationRefusal) -> DeclarationOutcome:
    return DeclarationOutcome(state, reason)


def take_skat(state: Declaring) -> DeclarationOutcome:
    if state.stage is Stage.DECLARED:
        return _refuse(state, DeclarationRefusal.ALREADY_DECLARED)
    if state.stage is not Stage.CHOOSING:
        return _refuse(state, DeclarationRefusal.OUT_OF_ORDER)
    return DeclarationOutcome(replace(state, stage=Stage.DISCARDING, hand=state.hand + state.skat, skat=()))


def kept_after_putting_back(held: tuple[Card, ...], cards: tuple[Card, ...]) -> tuple[Card, ...] | None:
    """What stays in the hand once `cards` are put back; None unless they are two distinct cards of those held."""
    if len(cards) != SKAT_SIZE or len(set(cards)) != SKAT_SIZE or not set(cards) <= set(held):
        return None
    return tuple(card for card in held if card not in cards)


def put_back(state: Declaring, cards: tuple[Card, ...]) -> DeclarationOutcome:
    if state.stage is Stage.DECLARED:
        return _refuse(state, DeclarationRefusal.ALREADY_DECLARED)
    if state.stage is not Stage.DISCARDING:
        return _refuse(state, DeclarationRefusal.OUT_OF_ORDER)
    kept = kept_after_putting_back(state.hand, cards)
    if kept is None:
        return _refuse(state, DeclarationRefusal.NOT_TWO_OF_THE_TWELVE)
    return DeclarationOutcome(replace(state, stage=Stage.PICKED, hand=kept, skat=cards))


@dataclass(frozen=True)
class DeclaringChoices:
    """What a declaration may say at a stage: whether it is a Hand game, the announcements, the games that take
    an announcement other than none (a Null game takes none) and the games it may be open in.
    """

    hand: bool
    announcements: frozenset[Announcement]
    announcement_games: frozenset[GameKind]
    ouvert_games: frozenset[GameKind]


_DECLARING_CHOICES: Final = {
    Stage.CHOOSING: DeclaringChoices(
        hand=True,
        announcements=frozenset(Announcement),
        announcement_games=frozenset(GameKind) - {GameKind.NULL},
        ouvert_games=frozenset(GameKind),
    ),
    Stage.PICKED: DeclaringChoices(
        hand=False,
        announcements=frozenset({Announcement.NONE}),
        announcement_games=frozenset(),
        ouvert_games=frozenset({GameKind.NULL}),
    ),
}


def declaring_choices(stage: Stage) -> DeclaringChoices | None:
    """The one owner of what `declare` accepts; none where no declaration is due."""
    return _DECLARING_CHOICES.get(stage)


def _declare_refusal(
    state: Declaring, kind: GameKind, *, hand: bool, ouvert: bool, announcement: Announcement
) -> DeclarationRefusal | None:
    if state.stage is Stage.DECLARED:
        return DeclarationRefusal.ALREADY_DECLARED
    choices = declaring_choices(state.stage)
    if choices is None:
        return DeclarationRefusal.OUT_OF_ORDER
    if hand != choices.hand:
        return DeclarationRefusal.OUT_OF_ORDER if choices.hand else DeclarationRefusal.LEVEL_NOT_ALLOWED_AFTER_PICK_UP
    if announcement not in choices.announcements or (ouvert and kind not in choices.ouvert_games):
        return DeclarationRefusal.LEVEL_NOT_ALLOWED_AFTER_PICK_UP
    if announcement is not Announcement.NONE and kind not in choices.announcement_games:
        return DeclarationRefusal.ANNOUNCEMENT_IN_NULL
    return None


def declare(
    state: Declaring, kind: GameKind, *, hand: bool, ouvert: bool, announcement: Announcement
) -> DeclarationOutcome:
    refusal = _declare_refusal(state, kind, hand=hand, ouvert=ouvert, announcement=announcement)
    if refusal is not None:
        return _refuse(state, refusal)
    if ouvert and kind.counts_card_points:
        announcement = Announcement.SCHWARZ
    declaration = Declaration(kind, hand=hand, ouvert=ouvert, announcement=announcement)
    return DeclarationOutcome(replace(state, stage=Stage.DECLARED, declaration=declaration))


@dataclass(frozen=True)
class TakeSkat:
    """The declarer picks up the skat."""


@dataclass(frozen=True)
class PutBack:
    """The declarer puts two cards back."""

    cards: tuple[Card, ...]


@dataclass(frozen=True)
class Declare:
    """The declarer names the game."""

    kind: GameKind
    hand: bool
    ouvert: bool
    announcement: Announcement


type DeclaringStep = TakeSkat | PutBack | Declare


def declaring_step(state: Declaring, step: DeclaringStep) -> DeclarationOutcome:
    if isinstance(step, TakeSkat):
        return take_skat(state)
    if isinstance(step, PutBack):
        return put_back(state, step.cards)
    return declare(state, step.kind, hand=step.hand, ouvert=step.ouvert, announcement=step.announcement)


def declaring_after(start: Declaring, steps: tuple[DeclaringStep, ...]) -> Declaring:
    return replay_log(start, steps, declaring_step, "declaring")
