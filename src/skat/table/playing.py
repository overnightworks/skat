import copy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Protocol

from skat.engine.cards import DECK
from skat.engine.deal import seats_from
from skat.engine.declaration import Announcement
from skat.engine.giving_up import (
    give_up,
    give_up_is_an_offer,
    opponent_gives_up,
    opponent_plays_open,
    refuse_give_up,
    shorten,
    throw_down,
)
from skat.engine.kontra import KontraRefusal
from skat.engine.narrowing import absent, present
from skat.engine.ramsch import RamschPlayedOut, RamschPlaying, play_ramsch_card
from skat.engine.tricks import CardPlayed, Ending, Playing, PlayRefusal, next_announcement, play_card, tricks_taken_by
from skat.table.awaiting import answerer_seats
from skat.table.bock import bock_after
from skat.table.game_cards import SeatedCard, game_cards_of
from skat.table.game_list import GameEnding, list_entry_of, ramsch_entry_of
from skat.table.hand_state import (
    an_opponents_request_stands,
    doubling_of,
    game_of,
    playing_of,
    positions_the_first_card_waits_on,
)
from skat.table.ready import ready_continuing
from skat.table.records import (
    CommandKind,
    Decision,
    GiveUpAsked,
    HandProgress,
    Refusal,
    ShorteningAsked,
    StandingRequest,
    TableRecord,
    command_kind,
)
from skat.table.rules import (
    AGREE_TO_GIVE_UP_COMMAND,
    DECLINE_GIVE_UP_COMMAND,
    GIVE_UP_COMMAND,
    PLAY_CARD_COMMAND,
    PLAY_OPEN_COMMAND,
    SHORTEN_COMMAND,
    THROW_DOWN_COMMAND,
    acting_position,
    card_text,
)

if TYPE_CHECKING:
    from skat.engine.bock import BockRounds
    from skat.engine.cards import Card
    from skat.engine.deal import Position
    from skat.engine.tricks import PlayedOut, PlayOutcome, Sides
    from skat.table.game_list import GameEntry
    from skat.table.kontra import KontraView
    from skat.table.records import Actor


@dataclass(frozen=True)
class PlayCardCommand:
    """A card played; the actor's seat and position come from the session, never from the client."""

    command_id: str
    table_id: str
    version: int
    card: Card


@dataclass(frozen=True)
class GiveUpCommand:
    """The caller gives up the game for his side; the actor's seat and position come from the session, never from the
    client.
    """

    command_id: str
    table_id: str
    version: int


@dataclass(frozen=True)
class ThrowDownCommand:
    """A side throws its cards down; the actor's seat and position come from the session, never from the client."""

    command_id: str
    table_id: str
    version: int


@dataclass(frozen=True)
class ShortenCommand:
    """The declarer shortens the game, demanding the level `claim` or none; the actor's seat and position come from the
    session, never from the client.
    """

    command_id: str
    table_id: str
    version: int
    claim: Announcement


@dataclass(frozen=True)
class PlayOpenCommand:
    """An opponent plays open; the actor's seat and position come from the session, never from the client."""

    command_id: str
    table_id: str
    version: int


@dataclass(frozen=True)
class AgreeToGiveUpCommand:
    """The other side says yes to a give-up or a shortening; the actor's seat and position come from the session."""

    command_id: str
    table_id: str
    version: int


@dataclass(frozen=True)
class DeclineGiveUpCommand:
    """The other side says no to a give-up or a shortening; the actor's seat and position come from the session."""

    command_id: str
    table_id: str
    version: int


class VersionedCommand(Protocol):
    """A request that names the table and the version of it that the client saw."""

    @property
    def table_id(self) -> str: ...

    @property
    def version(self) -> int: ...


def version_payload(command: VersionedCommand) -> str:
    """The receipt's payload: a retry repeats its original version, so another version is another request."""
    return f"{command.table_id}:{command.version}"


@dataclass(frozen=True)
class LastTrick:
    """The last completed trick: its cards in playing order from the seat that led it, and who took it."""

    cards: tuple[Card, ...]
    leader_seat: int
    taker_seat: int


@dataclass(frozen=True)
class TakenTricks:
    """How many tricks one seat has taken so far, 0 included."""

    seat: int
    tricks: int


@dataclass(frozen=True)
class GiveUpView:
    """A give-up waiting for the other side's answer, by seat: who asked, the opponent who said no to the declarer's,
    and, for an opponent's give-up that the declarer alone answers as an offer, `refusal_demands`, the level a refusal
    would demand from now on; None for every other give-up.
    """

    asking_seat: int
    declined_seat: int | None
    refusal_demands: Announcement | None = None


@dataclass(frozen=True)
class ShorteningView:
    """The declarer's shortening waiting for both opponents' yes, by seat: who asked, the level he demands and the
    opponent who said yes so far.
    """

    asking_seat: int
    claim: Announcement
    agreed_seat: int | None


@dataclass(frozen=True)
class OpenHand:
    """An opponent's remaining cards in deck order, open to every viewer because the declarer demanded play on after
    his wrong open play.
    """

    seat: int
    cards: tuple[Card, ...]


@dataclass(frozen=True)
class PlayingView:
    """The game in play as one viewer may see it; the turn is the seat that plays next. `shortening_refused_seat` is
    the opponent whose no to the declarer's shortening left his cards open, `open_play_seat` the opponent whose open
    play waits for the declarer's answer, `answerer_seats` the seats that answer the request that stands, none while
    no request stands, and `open_hands` the opponents' cards that stay open after it. `taken` is
    the completed tricks of each of the three seats in seat order, the same for every viewer. `demanded` is the level
    the declarer's refusals of give-ups raised beside the declared announcement, none until one and in a Ramsch.
    """

    turn_seat: int
    current_trick: tuple[SeatedCard, ...]
    last_trick: LastTrick | None
    taken: tuple[TakenTricks, ...]
    legal_cards: tuple[Card, ...]
    running_points: Sides | None
    give_up: GiveUpView | None
    shortening: ShorteningView | None
    shortening_refused_seat: int | None
    open_play_seat: int | None
    answerer_seats: tuple[int, ...]
    open_hands: tuple[OpenHand, ...]
    kontra: KontraView | None
    demanded: Announcement


def card_payload(command: PlayCardCommand) -> str:
    """The receipt's payload: a retry repeats its original version, so another version is another request."""
    return f"{command.table_id}:{command.version}:{card_text(command.card)}"


def decide_card(table: TableRecord, actor: Actor, command: PlayCardCommand) -> Decision:
    """One card: no hand, no chair, a stale version, the wrong phase, an opponent's give-up waiting for the declarer,
    a first card that waits for a Kontra word or its decline, then the engine's reason.

    The card that ends the game, a Ramsch's too, ends the hand; the Bock rounds are asked once its entry exists.
    """
    position = acting_position(table, actor, command.version)
    if isinstance(position, Refusal):
        return Decision(table, position)
    state = game_of(table)
    if state is None:
        return Decision(table, Refusal.WRONG_PHASE)
    if an_opponents_request_stands(state, table.progress.give_up):
        return Decision(table, Refusal.REQUEST_PENDING)
    if positions_the_first_card_waits_on(table):
        return Decision(table, KontraRefusal.WORDS_DUE)
    outcome = card_played(state, position, command.card)
    if outcome.refusal is not None:
        return Decision(table, outcome.refusal)
    plays = (*table.progress.plays, CardPlayed(position, command.card))
    played = outcome.state.result
    if played is None:
        return Decision(
            replace(table, version=table.version + 1, progress=replace(table.progress, plays=plays, give_up=None))
        )
    if isinstance(played, RamschPlayedOut):
        entry = replace(ramsch_entry_of(played, table), cards=game_cards_of(table, played))
        return Decision(_ended(table, entry, bock_after(table, played, entry)))
    return Decision(_ended_declared(table, played, GameEnding.PLAYED_OUT, None))


def card_played(
    state: Playing | RamschPlaying, position: Position, card: Card
) -> PlayOutcome[Playing] | PlayOutcome[RamschPlaying]:
    """The card in the game that runs: a Ramsch's cards and a declared game's are played alike by the engine."""
    if isinstance(state, RamschPlaying):
        return play_ramsch_card(state, position, card)
    return play_card(state, position, card)


def decide_give_up(table: TableRecord, actor: Actor, command: GiveUpCommand) -> Decision:
    """The caller gives up for his side: no hand, no chair, a stale version, the wrong phase, another request waiting.

    The declarer's give-up is decided last by the engine, which says whether the game ends at once, freely at any
    time at a table whose special rule says so. Where it asks for consent, the request is stored and the opponents are
    asked; a request already standing changes nothing. An opponent's give-up ends the game at once and binds his
    partner (ISkO 4.4.3), unless the engine says it is an offer at a table whose special rule makes a refusal cost
    Schneider: then it is stored and the declarer is asked. At a table whose special rule wants the partner's yes it is
    stored first and the partner is asked, and while it stands either opponent's give-up changes nothing. While an
    opponent's wrong open play waits for the declarer, every give-up is refused as pending.
    """
    position = acting_position(table, actor, command.version)
    if isinstance(position, Refusal):
        return Decision(table, position)
    state = playing_of(table)
    if state is None:
        return Decision(table, Refusal.WRONG_PHASE)
    asked = table.progress.give_up
    waits = an_opponents_request_stands(state, asked)
    if position is state.declared.declarer:
        return Decision(table, Refusal.REQUEST_PENDING) if waits else _declarer_gives_up(table, state, asked)
    if asked is None:
        return _opponent_gives_up(table, state, position)
    standing_open_play = isinstance(asked, GiveUpAsked) and asked.open_play
    return Decision(table) if waits and not standing_open_play else Decision(table, Refusal.REQUEST_PENDING)


def _opponent_gives_up(table: TableRecord, state: Playing, position: Position) -> Decision:
    if table.options.give_up.partner_agrees:
        return _with_request(table, GiveUpAsked(position))
    return _gives_up_binding_both(table, state, position)


def _gives_up_binding_both(table: TableRecord, state: Playing, asker: Position) -> Decision:
    """An opponent's give-up that binds both opponents: an offer to the declarer where the engine says it is one at
    this table, else the end of the game.
    """
    if give_up_is_an_offer(state, refusing_costs_schneider=table.options.give_up.refusing_costs_schneider):
        return _with_request(table, GiveUpAsked(asker, offer=True))
    return _end_of(table, opponent_gives_up(state), GameEnding.GIVEN_UP, asker)


def _declarer_gives_up(table: TableRecord, state: Playing, asked: StandingRequest | None) -> Decision:
    outcome = give_up(state, any_time=table.options.give_up.any_time)
    if outcome.refusal is not PlayRefusal.NEEDS_CONSENT:
        return _end_of(table, outcome, GameEnding.GIVEN_UP, state.declared.declarer)
    if asked is not None:
        return Decision(table, Refusal.REQUEST_PENDING) if isinstance(asked, ShorteningAsked) else Decision(table)
    return _with_request(table, GiveUpAsked(state.declared.declarer))


def _with_request(table: TableRecord, asked: StandingRequest | None) -> Decision:
    return Decision(replace(table, version=table.version + 1, progress=replace(table.progress, give_up=asked)))


def _with_the_cards_open(table: TableRecord, refused_by: Position) -> Decision:
    progress = replace(table.progress, give_up=None, shortening_refused_by=refused_by)
    return Decision(replace(table, version=table.version + 1, progress=progress))


def _with_the_demand(table: TableRecord, state: Playing) -> Decision:
    """The declarer refused an offer: the request ends and the level the engine names is demanded from now on."""
    refusing = table.options.give_up.refusing_costs_schneider
    outcome = refuse_give_up(state, refusing_costs_schneider=refusing)
    absent(outcome.refusal)
    progress = replace(table.progress, give_up=None, give_up_demanded=outcome.state.demanded)
    return Decision(replace(table, version=table.version + 1, progress=progress))


def _with_the_open_hand(table: TableRecord, opponent: Position) -> Decision:
    progress = replace(table.progress, give_up=None, played_open=table.progress.played_open | {opponent})
    return Decision(replace(table, version=table.version + 1, progress=progress))


def shorten_payload(command: ShortenCommand) -> str:
    """The receipt's payload: a retry repeats its original version, so another version is another request."""
    return f"{command.table_id}:{command.version}:{command.claim.value}"


def decide_shorten(table: TableRecord, actor: Actor, command: ShortenCommand) -> Decision:
    """The declarer shortens the game, with or without a demanded level: no hand, no chair, a stale version, the wrong
    phase, not the declarer, another request waiting, then the engine, which refuses a level the opponents put out of
    reach before anyone is asked. The request is stored and the opponents are asked; the same request again changes
    nothing.
    """
    position = acting_position(table, actor, command.version)
    if isinstance(position, Refusal):
        return Decision(table, position)
    state = playing_of(table)
    if state is None:
        return Decision(table, Refusal.WRONG_PHASE)
    if position is not state.declared.declarer:
        return Decision(table, Refusal.NOT_DECLARER)
    asked = table.progress.give_up
    if asked is not None and (
        an_opponents_request_stands(state, asked)
        or not isinstance(asked, ShorteningAsked)
        or asked.claim != command.claim
    ):
        return Decision(table, Refusal.REQUEST_PENDING)
    outcome = shorten(state, claim=command.claim)
    if outcome.refusal is PlayRefusal.CLAIM_OUT_OF_REACH:
        return Decision(table, outcome.refusal)
    return Decision(table) if asked is not None else _with_request(table, ShorteningAsked(position, command.claim))


def who_may_play_open(
    table: TableRecord, actor: Actor, version: int
) -> tuple[Playing, Position] | Refusal | PlayRefusal:
    """Who may play open: no hand, no chair, a stale version, the wrong phase, a request waiting, then not the
    declarer.
    """
    position = acting_position(table, actor, version)
    if isinstance(position, Refusal):
        return position
    state = playing_of(table)
    if state is None:
        return Refusal.WRONG_PHASE
    if table.progress.give_up is not None:
        return Refusal.REQUEST_PENDING
    if position is state.declared.declarer:
        return PlayRefusal.NOT_AN_OPPONENT
    return state, position


def decide_play_open(table: TableRecord, actor: Actor, command: PlayOpenCommand) -> Decision:
    """An opponent plays open, at any moment: whoever `who_may_play_open` lets through, decided by the engine's exact
    search under the table's row lock.

    Where the declarer could take no further trick the game ends at once and the rest goes to the opponents. Otherwise
    the open play was wrong and the declarer is asked, like an opponent's give-up, to accept the end or play on.
    """
    opponent = who_may_play_open(table, actor, command.version)
    if not isinstance(opponent, tuple):
        return Decision(table, opponent)
    state, position = opponent
    outcome = opponent_plays_open(state, position)
    absent(outcome.refusal)
    if present(outcome.state.result).ending is Ending.REST_TO_OPPONENTS:
        return _end_of(table, outcome, GameEnding.PLAYED_OPEN, position)
    return _with_request(table, GiveUpAsked(position, open_play=True))


def _answerer(
    table: TableRecord, actor: Actor, version: int
) -> tuple[Playing, StandingRequest, Position] | Refusal | PlayRefusal:
    """Who may answer a request: no hand, no chair, a stale version, the wrong phase, nothing asked, then an opponent
    for the declarer's request, the partner for an opponent's give-up and the declarer for an opponent's wrong open
    play or an offer.
    """
    position = acting_position(table, actor, version)
    if isinstance(position, Refusal):
        return position
    state = playing_of(table)
    if state is None:
        return Refusal.WRONG_PHASE
    asked = table.progress.give_up
    if asked is None:
        return Refusal.NO_REQUEST
    seats = seats_from(present(table.dealer))
    declarer = state.declared.declarer
    declarer_answers = _declarer_answers(asked)
    if seats[position] in answerer_seats(
        asking_seat=seats[asked.asker], declarer_seat=seats[declarer], declarer_answers=declarer_answers
    ):
        return state, asked, position
    if declarer_answers:
        return Refusal.NOT_DECLARER
    if position is declarer:
        return PlayRefusal.NOT_AN_OPPONENT
    return Refusal.ALREADY_ANSWERED


def _declarer_answers(asked: StandingRequest) -> bool:
    """True for an opponent's wrong open play and for his give-up offered to the declarer."""
    return isinstance(asked, GiveUpAsked) and (asked.open_play or asked.offer)


def decide_agree_to_give_up(table: TableRecord, actor: Actor, command: AgreeToGiveUpCommand) -> Decision:
    """The other side says yes: the game ends as the engine settles the give-up, by the seat that asked; the partner's
    yes to an opponent's give-up, where the engine says it is an offer, makes it the declarer's offer instead. The
    declarer's yes to an offer or to an opponent's wrong open play settles it as the opponents' give-up, written as
    given up or played open. The declarer's shortening needs both opponents' yes: the first is kept, the same
    opponent's again is refused as already answered, and the other's ends the game as the engine settles the
    shortening.
    """
    answering = _answerer(table, actor, command.version)
    if not isinstance(answering, tuple):
        return Decision(table, answering)
    state, asked, position = answering
    if isinstance(asked, ShorteningAsked):
        return _agree_to_shortening(table, state, asked, position)
    if an_opponents_request_stands(state, asked):
        if asked.open_play:
            return _end_of(table, opponent_gives_up(state), GameEnding.PLAYED_OPEN, asked.asker)
        if asked.offer:
            return _end_of(table, opponent_gives_up(state), GameEnding.GIVEN_UP, asked.asker)
        return _gives_up_binding_both(table, state, asked.asker)
    return _end_of(table, give_up(state, consented=True), GameEnding.GIVEN_UP, asked.asker)


def _agree_to_shortening(table: TableRecord, state: Playing, asked: ShorteningAsked, position: Position) -> Decision:
    if asked.agreed_by is None:
        return _with_request(table, ShorteningAsked(asked.asker, asked.claim, position))
    if asked.agreed_by is position:
        return Decision(table, Refusal.ALREADY_ANSWERED)
    return _end_of(table, shorten(state, all_agreed=True, claim=asked.claim), GameEnding.SHORTENED, asked.asker)


def decide_decline_give_up(table: TableRecord, actor: Actor, command: DeclineGiveUpCommand) -> Decision:
    """The other side says no. The partner's no to an opponent's give-up keeps the game going: the request ends. The
    declarer's no to an offer is a refusal: the game goes on and is won at the next level, which the engine names. His
    no to an opponent's wrong open play ends the request and leaves that opponent's cards open for the rest of the
    hand. An opponent's no to the declarer's give-up keeps the request for the other opponent, whose no
    ends it; a second no of the same opponent changes nothing. An opponent's no to the declarer's shortening ends it at
    once, and the game goes on scored by its play alone, with the declarer's cards open for the rest of the hand.
    """
    answering = _answerer(table, actor, command.version)
    if not isinstance(answering, tuple):
        return Decision(table, answering)
    state, asked, position = answering
    if isinstance(asked, ShorteningAsked):
        return _with_the_cards_open(table, position)
    if an_opponents_request_stands(state, asked):
        if asked.open_play:
            return _with_the_open_hand(table, asked.asker)
        return _with_the_demand(table, state) if asked.offer else _with_request(table, None)
    if asked.declined_by is position:
        return Decision(table)
    if asked.declined_by is not None:
        return _with_request(table, None)
    return _with_request(table, GiveUpAsked(asked.asker, position))


def decide_throw_down(table: TableRecord, actor: Actor, command: ThrowDownCommand) -> Decision:
    """A side throws its cards down: no hand, no chair, a stale version, the wrong phase, an opponent's give-up
    waiting for the declarer, then the engine.
    """
    position = acting_position(table, actor, command.version)
    if isinstance(position, Refusal):
        return Decision(table, position)
    state = playing_of(table)
    if state is None:
        return Decision(table, Refusal.WRONG_PHASE)
    if an_opponents_request_stands(state, table.progress.give_up):
        return Decision(table, Refusal.REQUEST_PENDING)
    return _end_of(table, throw_down(state, position), GameEnding.THROWN_DOWN, position)


PLAY_CARD: Final[CommandKind[PlayCardCommand]] = command_kind(PLAY_CARD_COMMAND, card_payload, decide_card)
GIVE_UP: Final[CommandKind[GiveUpCommand]] = command_kind(GIVE_UP_COMMAND, version_payload, decide_give_up)
SHORTEN: Final[CommandKind[ShortenCommand]] = command_kind(SHORTEN_COMMAND, shorten_payload, decide_shorten)
PLAY_OPEN: Final[CommandKind[PlayOpenCommand]] = command_kind(PLAY_OPEN_COMMAND, version_payload, decide_play_open)
AGREE_TO_GIVE_UP: Final[CommandKind[AgreeToGiveUpCommand]] = command_kind(
    AGREE_TO_GIVE_UP_COMMAND, version_payload, decide_agree_to_give_up
)
DECLINE_GIVE_UP: Final[CommandKind[DeclineGiveUpCommand]] = command_kind(
    DECLINE_GIVE_UP_COMMAND, version_payload, decide_decline_give_up
)
THROW_DOWN: Final[CommandKind[ThrowDownCommand]] = command_kind(THROW_DOWN_COMMAND, version_payload, decide_throw_down)


def _end_of(table: TableRecord, outcome: PlayOutcome, ending: GameEnding, ended_by: Position) -> Decision:
    """The hand ended with the result of a give-up or throw-down by `ended_by`."""
    played = outcome.state.result
    played = present(played)
    return Decision(_ended_declared(table, played, ending, ended_by))


def _ended_declared(
    table: TableRecord, played: PlayedOut, ending: GameEnding, ended_by: Position | None
) -> TableRecord:
    """The card, give-up or throw-down that ends a declared game ends the hand; the Bock rounds are asked once its
    entry exists. The entry keeps how the game ended, which the engine's ending does not say.
    """
    entry = replace(
        list_entry_of(played, table, doubling_of(table), ending, ended_by), cards=game_cards_of(table, played)
    )
    return _ended(table, entry, bock_after(table, played, entry))


def _ended(table: TableRecord, entry: GameEntry, bock: BockRounds) -> TableRecord:
    """The hand ends: its cards and steps go, its entry joins the list and the chairs that continue are ready."""
    return ready_continuing(
        copy.replace(
            table,
            version=table.version + 1,
            hand=None,
            progress=HandProgress(),
            game_list=(*table.game_list, entry),
            bock=bock,
        )
    )


def _legal_cards(state: Playing | RamschPlaying, viewer_positions: frozenset[Position]) -> tuple[Card, ...]:
    """The cards the engine accepts from the player on turn, in deck order, for that player alone."""
    turn = state.turn
    if turn not in viewer_positions:
        return ()
    held = state.hands[turn]
    return tuple(card for card in DECK if card in held and card_played(state, turn, card).refusal is None)


def _taken_of(state: Playing | RamschPlaying, seats: dict[Position, int]) -> tuple[TakenTricks, ...]:
    return tuple(
        TakenTricks(seat, tricks_taken_by(position, state.tricks))
        for position, seat in sorted(seats.items(), key=lambda each: each[1])
    )


def playing_view_of(
    state: Playing | RamschPlaying | None,
    dealer: int,
    viewer_positions: frozenset[Position],
    *,
    show_running_points: bool,
    asked: StandingRequest | None,
    shortening_refused_by: Position | None,
    played_open: frozenset[Position],
    kontra: KontraView | None,
) -> PlayingView | None:
    """The game in play for one viewer; None until a game is played.

    Everyone sees the turn, the trick in progress, the last completed trick and how many tricks each seat has taken.
    Only the seated player on turn gets the cards they may play, and nobody while the hand waits for a sitter or the
    game for the answer to an opponent's request, which the caller says by passing no viewer position.
    A table that shows the running points gives everyone the card points of the completed tricks, which leave out
    the skat; a Null game and a Ramsch have none. The words said are the caller's `kontra` view.
    A give-up, a shortening or a wrong open play waiting for the other side's answer, the opponent whose no to a
    shortening left the declarer's cards open, and the opponents whose open play the declarer would not accept, are the
    same for every viewer.
    """
    if state is None:
        return None
    seats = seats_from(dealer)
    last = state.tricks[-1] if state.tricks else None
    return PlayingView(
        turn_seat=seats[state.turn],
        current_trick=tuple(SeatedCard(seats[play.position], play.card) for play in state.current_plays),
        last_trick=None if last is None else LastTrick(last.cards, seats[last.leader], seats[last.taker]),
        taken=_taken_of(state, seats),
        legal_cards=_legal_cards(state, viewer_positions),
        running_points=state.tally.points
        if show_running_points and isinstance(state, Playing) and state.counts_card_points
        else None,
        give_up=_give_up_view_of(state, asked, seats),
        shortening=_shortening_view_of(asked, seats),
        shortening_refused_seat=None if shortening_refused_by is None else seats[shortening_refused_by],
        open_play_seat=_open_play_seat_of(asked, seats),
        answerer_seats=_answerer_seats_of(state, asked, seats),
        open_hands=_open_hands_of(state, played_open, seats),
        kontra=kontra,
        demanded=state.demanded if isinstance(state, Playing) else Announcement.NONE,
    )


def _give_up_view_of(
    state: Playing | RamschPlaying, asked: StandingRequest | None, seats: dict[Position, int]
) -> GiveUpView | None:
    if not isinstance(asked, GiveUpAsked) or asked.open_play:
        return None
    # An offer stands only in a suit or Grand game; the engine's next level above the one in force is its demand.
    refusal_demands = next_announcement(state.announcement) if asked.offer and isinstance(state, Playing) else None
    return GiveUpView(
        seats[asked.asker], None if asked.declined_by is None else seats[asked.declined_by], refusal_demands
    )


def _shortening_view_of(asked: StandingRequest | None, seats: dict[Position, int]) -> ShorteningView | None:
    if not isinstance(asked, ShorteningAsked):
        return None
    return ShorteningView(seats[asked.asker], asked.claim, None if asked.agreed_by is None else seats[asked.agreed_by])


def _open_play_seat_of(asked: StandingRequest | None, seats: dict[Position, int]) -> int | None:
    return seats[asked.asker] if isinstance(asked, GiveUpAsked) and asked.open_play else None


def _answerer_seats_of(
    state: Playing | RamschPlaying, asked: StandingRequest | None, seats: dict[Position, int]
) -> tuple[int, ...]:
    if asked is None or not isinstance(state, Playing):
        return ()
    return answerer_seats(
        asking_seat=seats[asked.asker],
        declarer_seat=seats[state.declared.declarer],
        declarer_answers=_declarer_answers(asked),
    )


def _open_hands_of(
    state: Playing | RamschPlaying, played_open: frozenset[Position], seats: dict[Position, int]
) -> tuple[OpenHand, ...]:
    return tuple(
        OpenHand(seats[position], tuple(card for card in DECK if card in state.hands[position]))
        for position in sorted(played_open, key=seats.__getitem__)
    )
