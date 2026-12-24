import re
import secrets
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol, Self, runtime_checkable

from skat.engine.bidding import BidRefusal
from skat.engine.deal import SEATS
from skat.engine.declaration import Announcement, DeclarationRefusal
from skat.engine.kontra import KontraOptions, KontraRefusal
from skat.engine.schieberamsch import GrandHandRule, PushOptions, PushRefusal
from skat.engine.tricks import PlayRefusal

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from skat.engine.bidding import AuctionStep
    from skat.engine.bock import BockOptions, BockRounds
    from skat.engine.deal import Deal, Position
    from skat.engine.declaration import DeclaringStep
    from skat.engine.kontra import Word, WordSaid
    from skat.engine.ramsch import RamschOptions
    from skat.engine.schieberamsch import DeclareGrandHand, Push, PushingRule, Put, Take
    from skat.engine.tricks import CardPlayed
    from skat.table.game_list import GameEntry, PassedInHand
    from skat.table.look_ids import StyleId

TABLE_ID_BYTES: Final = 16
TABLE_ID_PATTERN: Final = "[0-9a-f]{32}"
SERIES_LENGTH_STEP: Final = 3
SERIES_LENGTH_MIN: Final = 3
SERIES_LENGTH_MAX: Final = 99
SERIES_LENGTH_DEFAULT: Final = 36
BAGUETTE_PENALTY_MIN: Final = 1
BAGUETTE_PENALTY_MAX: Final = 1000
_TABLE_ID = re.compile(TABLE_ID_PATTERN)


@dataclass(frozen=True)
class OpaqueId:
    """An opaque 128-bit id, written as 32 lower-case hex digits; ids of two kinds are never equal."""

    value: str

    @classmethod
    def random(cls) -> Self:
        return cls(secrets.token_bytes(TABLE_ID_BYTES).hex())

    @classmethod
    def parse(cls, text: str) -> Self | None:
        return cls(text) if _TABLE_ID.fullmatch(text) else None


class OccupantKind(StrEnum):
    """Who sits in a chair: a person, or an agent with its own account; the stored token, also the answer's."""

    PERSON = "person"
    AGENT = "agent"


class Visibility(StrEnum):
    """Who the lobby lists a table to, chosen when it is opened and never changed: an open table is listed to every
    member, a private one only to its chair holders; both stay reachable by their link. The stored token, also the
    request's.
    """

    OPEN = "open"
    PRIVATE = "private"


class TableId(OpaqueId):
    """The id of a table."""


class RuleSetId(OpaqueId):
    """The id of a saved rule set."""


class WebPushSubscriptionId(OpaqueId):
    """The id of a stored web push subscription."""


@dataclass(frozen=True)
class StoredWebPushSubscription:
    """What a store of a subscription did: the id its row has, and whether no row held its address before."""

    id: WebPushSubscriptionId
    is_new: bool


@dataclass(frozen=True)
class Actor:
    """The account behind a request, as the server resolved it; a client never names one.

    `display_name` is the account's name for a person and the name its token carries for an agent, whose
    `owner_account` is the account its token names as the one it works for.
    """

    account_id: str
    display_name: str
    kind: OccupantKind = OccupantKind.PERSON
    owner_account: str | None = None


class RamschOccasion(StrEnum):
    """When a table plays a Ramsch; the stored token, also the request's and the answer's.

    `PASSED_IN` plays a hand all three pass as a Ramsch. `BOCK_ROUNDS` follows each Bock round with a Ramsch round of
    three games with no auction and passes a hand all three pass in. `PASSED_IN_AND_BOCK_ROUNDS` does both.
    """

    PASSED_IN = "passed-in"
    BOCK_ROUNDS = "bock-rounds"
    PASSED_IN_AND_BOCK_ROUNDS = "passed-in-and-bock-rounds"

    @property
    def on_the_third_pass(self) -> bool:
        return self is not RamschOccasion.BOCK_ROUNDS

    @property
    def after_bock_rounds(self) -> bool:
        return self is not RamschOccasion.PASSED_IN


@dataclass(frozen=True)
class RamschSetting:
    """A table's Ramsch: when it is played, how the engine reckons it, and what a take, a push and the cards put back
    do before its first card; None for `pushing` plays a Ramsch without that stage. `grand_hand` is a stage's step and
    is `OFF` where there is none.
    """

    occasion: RamschOccasion
    reckoning: RamschOptions
    pushing: PushingRule | None = None
    grand_hand: GrandHandRule = GrandHandRule.OFF

    @property
    def push_options(self) -> PushOptions | None:
        """What the engine's stage reads; None at a Ramsch without the stage."""
        return None if self.pushing is None else PushOptions(self.pushing, self.grand_hand)


@dataclass(frozen=True)
class GiveUpOptions:
    """The special rules of giving up a table may play instead of ISkO 4.4; all off is the ISkO.

    `partner_agrees` lets a defender's give-up end the game only with his partner's yes, where the ISkO ends it at once.
    `any_time` lets the declarer give up freely whatever cards he holds, where the ISkO wants an opponent's yes once he
    holds fewer than nine. `refusing_costs_schneider` makes a defender's give-up an offer the declarer may refuse, which
    raises the level the game is won at by one step, where the ISkO ends the game at once.
    """

    partner_agrees: bool = False
    any_time: bool = False
    refusing_costs_schneider: bool = False


@dataclass(frozen=True)
class BaguetteOptions:
    """The house rule „Brötchen und Baguette“: the points its penalty takes."""

    penalty: int = 50

    def __post_init__(self) -> None:
        if not BAGUETTE_PENALTY_MIN <= self.penalty <= BAGUETTE_PENALTY_MAX:
            message = f"a Baguette penalty runs from {BAGUETTE_PENALTY_MIN} to {BAGUETTE_PENALTY_MAX} points"
            raise ValueError(message)


@dataclass(frozen=True)
class TableOptions:
    """The rule options a series is played with; they stay fixed for that series and the default is the official rules.

    `show_running_points` shows everyone the card points each side has taken in completed tricks while a suit or
    Grand game is played. `kontra` makes the table play the words Kontra and Re up to its reach; None plays without.
    `bock` makes the table deal Bock rounds as its triggers and overlap say; None plays without.
    `ramsch` makes the table play a Ramsch where its occasion says, a hand all three pass instead of passing it in;
    None plays the International Skat Order, which has no Ramsch. `give_up` holds the special rules of giving up.
    `baguette` makes the table keep who sat in each hand all three pass in; None plays without.
    """

    show_running_points: bool = False
    kontra: KontraOptions | None = None
    bock: BockOptions | None = None
    ramsch: RamschSetting | None = None
    give_up: GiveUpOptions = GiveUpOptions()
    baguette: BaguetteOptions | None = None


@dataclass(frozen=True)
class CreateTable:
    """The command to open a table; `command_id` is the client's key for retrying it, `series_length` the number of
    games its series runs, or None for a table that plays on, `options` the table's rule options and `visibility`
    who the lobby lists it to.
    """

    command_id: str
    series_length: int | None = None
    options: TableOptions = TableOptions()
    visibility: Visibility = Visibility.OPEN


@dataclass(frozen=True)
class SitDown:
    """The command to take a chair; `command_id` is the client's key for retrying it."""

    command_id: str
    table_id: str
    seat: int


@dataclass(frozen=True)
class StandUp:
    """The command to leave one's own chair."""

    command_id: str
    table_id: str


@dataclass(frozen=True)
class StopPlaying:
    """The command „Aufhören“ at the series' end: it ends the table for everyone; the chair comes from the session."""

    command_id: str
    table_id: str


@dataclass(frozen=True)
class SendAway:
    """The command to send an agent away from its chair; `agent_account` is the agent whose chair is freed."""

    command_id: str
    table_id: str
    agent_account: str


class Refusal(StrEnum):
    """Why a table command changed nothing."""

    SEAT_TAKEN = "seat-taken"
    ALREADY_SEATED = "already-seated"
    NOT_SEATED = "not-seated"
    HAND_RUNNING = "hand-running"
    NO_HAND = "no-hand"
    STALE_VERSION = "stale-version"
    WRONG_PHASE = "wrong-phase"
    NOT_DECLARER = "not-declarer"
    NO_REQUEST = "no-request"
    ALREADY_ANSWERED = "already-answered"
    REQUEST_PENDING = "request-pending"
    NO_RESULT = "no-result"
    STALE_RESULT = "stale-result"
    STALE_SERIES = "stale-series"
    STALE_SETTINGS = "stale-settings"
    SERIES_OVER = "series-over"
    NO_SERIES = "no-series"
    SERIES_NOT_OVER = "series-not-over"
    NO_GAME_YET = "no-game-yet"
    NO_PROPOSAL = "no-proposal"
    END_REFUSED = "end-refused"
    RULE_OFF = "rule-off"
    NOT_AN_AGENT = "not-an-agent"
    SEAT_OPEN = "seat-open"
    OWN_SEAT_ONLY = "own-seat-only"
    ANSWER_TIME_OVER = "answer-time-over"
    NOT_ALLOWED = "not-allowed"
    HAND_NOT_OPEN = "hand-not-open"
    NOT_EVERYONE_AGREED = "not-everyone-agreed"
    NO_SHARING_LIST = "no-sharing-list"


type CommandRefusal = Refusal | BidRefusal | DeclarationRefusal | PlayRefusal | KontraRefusal | PushRefusal

# `PlayRefusal`, `KontraRefusal` and `PushRefusal` share their `over` token, and `PlayRefusal` and `PushRefusal` their
# `not-your-turn`, with `BidRefusal`, and `PushRefusal` its `out-of-order` and `not-two-of-the-twelve` with
# `DeclarationRefusal`: the wire string is the same either way, and the owner listed last keeps a shared token.
_REFUSALS_BY_TOKEN: Final[dict[str, CommandRefusal]] = {
    refusal.value: refusal
    for refusal in (*Refusal, *PushRefusal, *PlayRefusal, *KontraRefusal, *BidRefusal, *DeclarationRefusal)
}


def parsed_refusal(token: str) -> CommandRefusal:
    """The refusal a stored receipt names, whichever owner holds the token; a token nobody owns raises."""
    return _REFUSALS_BY_TOKEN[token]


@dataclass(frozen=True)
class Occupant:
    """Who sits in a chair; an agent's `owner_account` is who it works for and its `keep_days` the days its runner
    keeps what it remembers of its stay, as its accept named them, None when it named none. Both are kept only while it
    holds the chair.
    """

    account_id: str
    display_name: str
    kind: OccupantKind
    owner_account: str | None = None
    keep_days: int | None = None

    @property
    def is_agent(self) -> bool:
        return self.kind is OccupantKind.AGENT


@dataclass(frozen=True)
class TurnStatement:
    """The last `set_turn_state` statement of the member at a chair: why its turns there stop, as the token of the
    outcome the agents library names, or None when they answer; whether a turn of its runs; and when it stated it.

    A statement says `thinking` or a stop and never both.
    """

    stopped: str | None
    thinking: bool
    stated_at: datetime


@dataclass(frozen=True)
class Nudges:
    """The nudges a chair has had at the table version `version`: the seat of each nudger in the order made and the
    time of the latest. A chair's nudges count only while `version` is the table's.
    """

    version: int
    nudgers: tuple[int, ...]
    last_at: datetime

    @property
    def count(self) -> int:
        return len(self.nudgers)

    @property
    def by_seat(self) -> int:
        """The seat of the latest nudger."""
        return self.nudgers[-1]


@dataclass(frozen=True)
class Chair:
    """A chair and who sits on it; `ready` says its occupant is ready for the next hand,
    by a tap of „Weiter“, by sitting down while a result is pending, or, after a series' end, by a tap of
    „Neue Serie“.

    `turn_state` is what the occupant last stated about its turns, its own field and no part of the occupant; a chair
    changes hands only through `with_occupant`, which leaves the new chair with none.

    `seated_at` is the table version its seating produced, and 0 for a free chair: versions only grow, so
    it names the occupant's stay and no two stays of one account at a table share it.

    `continues` is a seated member's standing word, said and taken back: its chair is ready in the commit that makes
    each result. It stays through hands, an agent's through series too, a person's ends with the series, and it goes
    with the occupant, since a chair changes hands only through `with_occupant`.

    `nudges` are the latest nudges of the chair, kept beside the chair and never written by a save of the table.
    """

    seat: int
    occupant: Occupant | None
    ready: bool = False
    turn_state: TurnStatement | None = None
    seated_at: int = 0
    continues: bool = False
    nudges: Nudges | None = None


@dataclass(frozen=True)
class GiveUpAsked:
    """A give-up waiting for the other side's answer: who asked, the declarer or an opponent, and the opponent who said
    no to the declarer's give-up. An opponent's open play that the check found wrong is asked of the declarer alone as
    `open_play`, and an opponent's give-up that the declarer may refuse as `offer`.
    """

    asker: Position
    declined_by: Position | None = None
    open_play: bool = False
    offer: bool = False


@dataclass(frozen=True)
class ShorteningAsked:
    """The declarer's shortening waiting for the opponents' answer: the level he demands in `claim` and the opponent
    who said yes so far in `agreed_by`; it needs both yeses and ends with the first no.
    """

    asker: Position
    claim: Announcement
    agreed_by: Position | None = None


type StandingRequest = GiveUpAsked | ShorteningAsked


type PushingStep = Take | Put | Push | DeclareGrandHand


@dataclass(frozen=True)
class NoWordSaid:
    """A seat's answer that it says no word now: the seat's position and the word it may say, which stays open."""

    position: Position
    word: Word


@dataclass(frozen=True)
class SeatHeld:
    """An account that held a chair of the running hand and left it, with that chair's number."""

    account_id: str
    seat: int


@dataclass(frozen=True)
class FormerHolder:
    """The name of whoever held a chair of the running hand and left it, while that chair stays open."""

    seat: int
    display_name: str


class PlanMode(StrEnum):
    """What the auction does for a seat above its limit: a fixed limit passes for it, an ask limit awaits it."""

    FIXED = "fixed"
    ASK = "ask"


@dataclass(frozen=True)
class BidLimit:
    """A seat's private „halten bis“: one value of the bid ladder, held, bid and passed up to as its `mode` says."""

    value: int
    mode: PlanMode = PlanMode.ASK


@dataclass(frozen=True)
class PassAhead:
    """A seat's private „Weg“ said ahead: at its turn in the auction it passes."""


@dataclass(frozen=True)
class JumpTo:
    """A seat's private jump said ahead: at its next turn to bid it names `value` at once, when that is above the
    standing bid, and the plan is spent.
    """

    value: int


type AuctionPlan = BidLimit | PassAhead | JumpTo


@dataclass(frozen=True)
class SeatPlan:
    """The plan of the player in a chair, kept with the hand."""

    seat: int
    plan: AuctionPlan


@dataclass(frozen=True)
class HandProgress:
    """What has happened in the running hand so far; a later phase adds its own field. The words are said beside the
    cards, so each carries how many cards were played before it. `pushing` holds the steps of a Ramsch's stage before
    its first card.

    `give_up`, `no_words` and `abort_yes` are no step logs: the end of the hand or a deal clears them, a card clears
    `give_up`, and a chair that changes hands takes its seat's part of them, except the no-word answers at a first-card
    table, which are declines for good. `abort_yes` holds the seats that voted to abort the hand while one of its
    chairs is open; empty means no proposal. `seats_held` ends with the hand likewise.
    A chair left in the hand names its leaver in `former_holders` until someone sits in it or the hand ends.

    `shortening_refused_by` is the opponent whose no to the declarer's shortening left his cards open for the rest of
    the hand; a card keeps it and the end of the hand or a deal clears it. `played_open` is the opponents whose wrong
    open play the declarer answered with a demand to play on: their cards stay open for the rest of the hand the same
    way. `give_up_demanded` is the level the declarer's refusals of an opponent's give-up raised, which the game is won
    at beside its declaration's announcement; it lives the same way, and none is no demand.

    `aborted` says the hand ended by a vote to abort it; such a hand keeps no step, and the next deal clears the end.

    `plans` holds at most one private auction plan per chair. It is no step log: a step of the auction leaves it, and
    the end of the hand, a deal and a chair that changes hands clear it.
    """

    auction: tuple[AuctionStep, ...] = ()
    declaring: tuple[DeclaringStep, ...] = ()
    plays: tuple[CardPlayed, ...] = ()
    give_up: StandingRequest | None = None
    shortening_refused_by: Position | None = None
    played_open: frozenset[Position] = frozenset()
    give_up_demanded: Announcement = Announcement.NONE
    words: tuple[WordSaid, ...] = ()
    no_words: frozenset[NoWordSaid] = frozenset()
    pushing: tuple[PushingStep, ...] = ()
    seats_held: frozenset[SeatHeld] = frozenset()
    former_holders: frozenset[FormerHolder] = frozenset()
    abort_yes: frozenset[int] = frozenset()
    aborted: bool = False
    plans: frozenset[SeatPlan] = frozenset()

    def plan_of(self, seat: int) -> AuctionPlan | None:
        """The plan the player in the chair `seat` made for the auction; None when it has none."""
        return next((each.plan for each in self.plans if each.seat == seat), None)

    def plans_without(self, seat: int) -> frozenset[SeatPlan]:
        """The plans of the chairs but `seat`."""
        return frozenset(each for each in self.plans if each.seat != seat)

    def former_holder_name(self, seat: int) -> str | None:
        """The name of whoever left the chair `seat` in this hand, or None when no one is on record for it."""
        return next((holder.display_name for holder in self.former_holders if holder.seat == seat), None)


@dataclass(frozen=True)
class EndProposal:
    """A proposal to end the series between games: the seat that proposed it, the seats that agreed so far, the
    proposer's among them, and the instant it was made, from which the seats that stay silent count as no. The series
    ends once every seat agreed, so a proposal never holds all three.
    """

    proposer: int
    agreed: frozenset[int]
    asked_at: datetime

    def __post_init__(self) -> None:
        if self.proposer not in self.agreed:
            message = "the proposer of an end agrees to it"
            raise ValueError(message)
        if self.agreed >= set(SEATS):
            message = "a proposal every seat agreed to has ended the series"
            raise ValueError(message)

    @classmethod
    def by(cls, proposer: int, asked_at: datetime) -> Self:
        """The proposal of `proposer` alone, made at `asked_at`."""
        return cls(proposer, frozenset({proposer}), asked_at)


def check_series_length(length: int) -> None:
    """A series runs a multiple of three games from three to ninety-nine, whoever sets the length."""
    if not SERIES_LENGTH_MIN <= length <= SERIES_LENGTH_MAX or length % SERIES_LENGTH_STEP:
        message = (
            f"a series length is a multiple of {SERIES_LENGTH_STEP} from {SERIES_LENGTH_MIN} to {SERIES_LENGTH_MAX}"
        )
        raise ValueError(message)


@dataclass(frozen=True)
class NextSettings:
    """What the next series of a table is dealt with: its `length` in games and its rule `options`. `revision` counts
    the saves since the series ended, 0 for the settings the last series carries over, so a „Neue Serie“ names the
    settings it answers.
    """

    length: int
    options: TableOptions
    revision: int

    def __post_init__(self) -> None:
        check_series_length(self.length)
        if self.revision < 0:
            message = "the revision of settings counts saves"
            raise ValueError(message)


@dataclass(frozen=True)
class Series:
    """A table's series: its fixed `length` in games, the `deals` made so far, a passed-in hand included, whether it
    `ended_early` by consent of every seat before its last game and the `end_proposal` standing between two games.
    `end_refused_by` names the seats whose no, or silence, ended the last proposal, until the next deal. `number`
    numbers the table's series, 1 for the first. Once the series is over, `new_series_asked_at` is the instant the
    first seat chose „Neue Serie“, from which a seat that stays silent counts as no; the minute stands only while a
    seated seat is still silent. `next_settings` holds the settings a seat saved for the next series, None while it
    carries this one's over.
    """

    length: int
    deals: int
    ended_early: bool = False
    end_proposal: EndProposal | None = None
    end_refused_by: frozenset[int] = frozenset()
    number: int = 1
    new_series_asked_at: datetime | None = None
    next_settings: NextSettings | None = None

    def __post_init__(self) -> None:
        check_series_length(self.length)
        if not 0 <= self.deals <= self.length:
            message = f"a series of {self.length} games has no {self.deals} deals"
            raise ValueError(message)
        if self.ended_early and self.end_proposal is not None:
            message = "a series that ended early holds no proposal"
            raise ValueError(message)
        if self.ended_early and self.deals == self.length:
            message = "a series that played its last game did not end early"
            raise ValueError(message)
        if self.end_proposal is not None and self.end_refused_by:
            message = "a standing proposal follows no refusal"
            raise ValueError(message)
        if self.number < 1:
            message = "a series is numbered from one"
            raise ValueError(message)
        self._check_the_ask_for_new_series()
        if self.next_settings is not None and not self.is_over:
            message = "only a series that is over holds settings for the next one"
            raise ValueError(message)

    @property
    def is_over(self) -> bool:
        """Its last game was played or it ended early; a running hand is no concern of the series itself."""
        return self.ended_early or self.deals == self.length

    def _check_the_ask_for_new_series(self) -> None:
        if self.new_series_asked_at is None:
            return
        if not self.is_over:
            message = "only a series that is over asks for its seats' „Neue Serie“"
            raise ValueError(message)
        if self.end_proposal is not None:
            message = "a series that asks for „Neue Serie“ holds no proposal"
            raise ValueError(message)


@dataclass(frozen=True)
class EntryTraces:
    """The traces, opaque `traceparent` texts, of the requests the table's latest version and its latest hand's acts
    entered in: the request that moved the table to its version, the request of each step of the hand by its slot, the
    deal's slot being 1, and the request that ended the hand, which every act ending it carries. A version or a step
    the release before wrote, or one written outside a trace, has none.
    """

    version: str | None = None
    steps: tuple[tuple[int, str], ...] = ()
    ending: str | None = None


@dataclass(frozen=True)
class TableRecord:
    """A table as stored; its game list and the hands all three passed in, kept only with the Baguette option, outlive
    every deal of their series and go with the next series' first deal or with the table. `bock` holds the pending Bock
    rounds, none at a table without Bock and after a series' end. `style` is the look the whole table shares; it stays
    over hands and series. `waiting_since` is the time its version last changed, which the service stamps where it saves
    a change of the version; `ask_due_at` is the time the next pulse of an ask falls due, stamped with it and None while
    no agent sits there or no ask is left. `traces` are the traces its version and its acts entered in."""

    id: TableId
    version: int
    chairs: tuple[Chair, ...]
    dealer: int | None
    hand: Deal | None
    progress: HandProgress
    game_list: tuple[GameEntry, ...]
    passed_in_hands: tuple[PassedInHand, ...]
    series: Series | None
    options: TableOptions
    bock: BockRounds
    visibility: Visibility
    style: StyleId
    waiting_since: datetime
    traces: EntryTraces = EntryTraces()
    ask_due_at: datetime | None = None


class EndReason(StrEnum):
    """Why a table ended; the stored token and the one the answer carries. `CLOSED` is a table ended for everyone by a
    person: an opener's close names her, which only stored tombstones carry, and „Aufhören“ and the silent minute at
    the series' end name nobody.
    """

    EMPTY = "empty"
    UNPLAYED = "unplayed"
    CLOSED = "closed"


@dataclass(frozen=True)
class Ending:
    """How a table ended: the reason and the one fact that comes with it, stored so a later change of the setting
    never changes what an old link says.
    """

    reason: EndReason
    empty_seconds: int | None = None
    unplayed_days: int | None = None
    closed_by_name: str | None = None

    @classmethod
    def empty(cls, seconds: int) -> Self:
        """Nobody was at the table for `seconds` while no hand was dealt."""
        return cls(EndReason.EMPTY, empty_seconds=seconds)

    @classmethod
    def unplayed(cls, days: int) -> Self:
        """A dealt table was not played at for `days` days."""
        return cls(EndReason.UNPLAYED, unplayed_days=days)

    @classmethod
    def stopped(cls) -> Self:
        """A seat chose „Aufhören“ at the series' end, or one stayed silent for the minute; it names nobody, so the
        release before reads it as a close of unknown opener.
        """
        return cls(EndReason.CLOSED)


@dataclass(frozen=True)
class PlayedSeries:
    """One series' games and passed-in hands, kept only with the Baguette option, with the options the series was played
    under, so what reads them never reads the table's present options.
    """

    number: int
    options: TableOptions
    game_list: tuple[GameEntry, ...]
    passed_in_hands: tuple[PassedInHand, ...]

    def with_game(self, entry: GameEntry) -> PlayedSeries:
        """The series with `entry` played as its next game."""
        return PlayedSeries(self.number, self.options, (*self.game_list, entry), self.passed_in_hands)

    def with_passed_in_hand(self, hand: PassedInHand) -> PlayedSeries:
        """The series with `hand` passed in as its latest one."""
        return PlayedSeries(self.number, self.options, self.game_list, (*self.passed_in_hands, hand))


@dataclass(frozen=True)
class EndedTable:
    """What stays of an ended table: its id, version and how it ended, and its last series with a finished game or a
    booked Baguette, None for a table with neither.
    """

    id: TableId
    version: int
    ending: Ending
    last_series: PlayedSeries | None = None


@dataclass(frozen=True)
class NewHand:
    """A hand about to start: the seat that deals it and the cards dealt."""

    dealer: int
    hand: Deal


@dataclass(frozen=True)
class Decision:
    """The table after a command; a refusal leaves it as it was and names who holds a taken chair."""

    table: TableRecord
    refusal: CommandRefusal | None = None
    holder: str | None = None


@dataclass(frozen=True)
class Receipt:
    """What a command did, kept under (account, command id) so a retry answers with the same result."""

    account_id: str
    command_id: str
    command: str
    payload: str
    table_id: TableId
    refusal: CommandRefusal | None = None
    holder: str | None = None


@dataclass(frozen=True)
class Replay:
    """A stored receipt's request, with the table it produced."""

    command: str
    payload: str
    table: TableRecord | EndedTable
    refusal: CommandRefusal | None = None
    holder: str | None = None


class AddressedCommand(Protocol):
    """A request the table runs: `command_id` is the client's key for retrying it, `table_id` names the table."""

    @property
    def command_id(self) -> str: ...

    @property
    def table_id(self) -> str: ...


@runtime_checkable
class VersionedCommand(AddressedCommand, Protocol):
    """A request that names the table version it was made against."""

    @property
    def version(self) -> int: ...


@dataclass(frozen=True)
class CommandKind[C: AddressedCommand]:
    """A receipted table command, declared once beside its decision: the receipt's `name`, the receipt's `payload` of
    a request, and how a request `decide`s a table, which reads the clock it is given only when it needs it.
    """

    name: str
    payload: Callable[[C], str]
    decide: Callable[[TableRecord, Actor, C, Callable[[], datetime]], Decision]


def command_kind[C: AddressedCommand](
    name: str, payload: Callable[[C], str], decide: Callable[[TableRecord, Actor, C], Decision]
) -> CommandKind[C]:
    """The kind of a command whose decision does not read the clock."""
    return CommandKind(name, payload, lambda table, actor, command, _now: decide(table, actor, command))


def clocked_command_kind[C: AddressedCommand](
    name: str, payload: Callable[[C], str], decide: Callable[[TableRecord, Actor, C, datetime], Decision]
) -> CommandKind[C]:
    """The kind of a command whose decision takes the time; it reads the clock only when it decides."""
    return CommandKind(name, payload, lambda table, actor, command, now: decide(table, actor, command, now()))


def table_payload(command: AddressedCommand) -> str:
    """The receipt's payload of a request that has no number a client could name: the table alone."""
    return command.table_id
