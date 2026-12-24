from collections import Counter
from dataclasses import dataclass, field, replace
from enum import StrEnum
from operator import itemgetter
from typing import TYPE_CHECKING, TypedDict

from skat.engine.baguette import CountedHand, walk_baguettes
from skat.engine.bock import bock_factor, bock_settlement
from skat.engine.deal import SEATS, positions_from, seats_from
from skat.engine.declaration import Announcement
from skat.engine.kontra import KontraReach, doubled_reckoning, doubled_settlement
from skat.engine.narrowing import present
from skat.engine.ramsch import ramsch_losers, ramsch_rules_of, reckon_ramsch
from skat.engine.schieberamsch import push_factor
from skat.engine.score import Reckoning, Settlement, announcement_missed, overbid, settle
from skat.engine.tricks import announcement_in_force, opponents_points_of
from skat.engine.value import Breakdown, breakdown_of, value_of
from skat.table.hand_state import pushing_of
from skat.table.rules import result_pending

if TYPE_CHECKING:
    from skat.engine.deal import Position
    from skat.engine.declaration import Declaration
    from skat.engine.kontra import Doubling, Word
    from skat.engine.ramsch import RamschPlayedOut
    from skat.engine.tricks import PlayedOut
    from skat.engine.value import Level, Matadors
    from skat.table.game_cards import GameCards
    from skat.table.records import OccupantKind, PlayedSeries, TableOptions, TableRecord


class GameEnding(StrEnum):
    """How a declared game ended, as the table knows it; the engine's ending cannot tell a give-up from a game its
    points decided.
    """

    PLAYED_OUT = "played-out"
    GIVEN_UP = "given-up"
    THROWN_DOWN = "thrown-down"
    SHORTENED = "shortened"
    PLAYED_OPEN = "played-open"


@dataclass(frozen=True)
class ListEntry:
    """One finished game in the table's list: who sat where, what was played, and what it scored.

    Schneider and Schwarz are the levels the valuation counted; the matadors are None exactly in Null. Each seat's
    display name is the one held at the end of the game, None for an entry stored before names were kept; so is each
    seat's kind. The score
    is the list score with the Bock factor and the doubling applied; `bock_factor` is 1 outside a Bock game and
    `kontra_word` the last word said, None for a game without one. `ended_by_seat` is the seat whose give-up or
    throw-down ended the game, None exactly when the game was played out. `demanded` is the level the declarer's
    refusals of a give-up raised, beside the declaration's announcement, and none is no demand. `cards` are the
    game's cards while the entry waits to be saved and None once read back; they stay out of the comparison, so a
    stored entry equals its record.
    """

    seat_accounts: tuple[str, str, str]
    seat_names: tuple[str | None, str | None, str | None]
    seat_kinds: tuple[OccupantKind | None, OccupantKind | None, OccupantKind | None]
    declarer_seat: int
    declaration: Declaration
    schneider: bool
    schwarz: bool
    matadors: Matadors | None
    won: bool
    bid: int
    game_value: int
    settled_value: int
    score: int
    declarer_points: int
    kontra_word: Word | None
    bock_factor: int
    ending: GameEnding
    ended_by_seat: int | None
    demanded: Announcement = Announcement.NONE
    cards: GameCards | None = field(default=None, compare=False)

    @property
    def opponents_points(self) -> int:
        return opponents_points_of(self.declarer_points)

    @property
    def announcement(self) -> Announcement:
        """The level in force: the declaration's announcement or the demand, the higher."""
        return announcement_in_force(self.declaration.announcement, self.demanded)

    @property
    def overbid(self) -> bool:
        return overbid(self.game_value, self.bid)

    @property
    def breakdown(self) -> Breakdown:
        return breakdown_of(
            self.declaration,
            self.matadors,
            schneider=self.schneider,
            schwarz=self.schwarz,
            announcement=self.announcement,
        )

    @property
    def levels(self) -> tuple[Level, ...]:
        return self.breakdown.levels


@dataclass(frozen=True)
class RamschEntry:
    """One finished Ramsch in the table's list, by seat: the card points each seat counted, its list score, the seat
    that took all ten tricks and won by it (None if no seat did or the table scores it as any loser) and whether
    a seat with no trick doubled the loser's score. Each seat's display name and kind are the ones held at the end of
    the game, None for an entry stored before they were kept.
    `bock_factor` is the Bock factor the Ramsch ran under, 1 outside a Bock game, and `pushes` the times the skat was
    pushed on unseen; the scores are multiplied by both, a Durchmarsch's too unless the table scores it flat. `cards`
    are the game's cards as they are for a declared game's entry.
    """

    seat_accounts: tuple[str, str, str]
    seat_names: tuple[str | None, str | None, str | None]
    seat_kinds: tuple[OccupantKind | None, OccupantKind | None, OccupantKind | None]
    seat_points: tuple[int, int, int]
    seat_scores: tuple[int, int, int]
    durchmarsch_seat: int | None
    jungfrau: bool
    bock_factor: int
    pushes: int
    cards: GameCards | None = field(default=None, compare=False)

    @property
    def loser_seats(self) -> tuple[int, ...]:
        """The seats that lost, by the engine's reading of the counted points; none after a Durchmarsch that scored."""
        counted: dict[int, int] = dict(zip(SEATS, self.seat_points, strict=True))
        return tuple(sorted(ramsch_losers(counted, sweeper=self.durchmarsch_seat)))


type GameEntry = ListEntry | RamschEntry


@dataclass(frozen=True)
class PassedInHand:
    """A hand all three passed in: who sat where, as a list entry holds it, and `after_game`, the number of finished
    games its series had before it. It is a row of its own and no list entry.
    """

    seat_accounts: tuple[str, str, str]
    seat_names: tuple[str | None, str | None, str | None]
    seat_kinds: tuple[OccupantKind, OccupantKind, OccupantKind]
    after_game: int


class SeatFields[Kind: OccupantKind | None](TypedDict):
    """Who sat in a hand, by seat, as each of its records holds it; `Kind` says whether a kind may be missing."""

    seat_accounts: tuple[str, str, str]
    seat_names: tuple[str | None, str | None, str | None]
    seat_kinds: tuple[Kind, Kind, Kind]


def _seat_fields(table: TableRecord) -> SeatFields[OccupantKind]:
    """Who sits where as a hand ends, by seat."""
    occupants = tuple(chair.occupant for chair in table.chairs if chair.occupant is not None)
    # Every hand command is refused while a chair is open, so a hand ends with three seated people.
    first, second, third = occupants
    return SeatFields(
        seat_accounts=(first.account_id, second.account_id, third.account_id),
        seat_names=(first.display_name, second.display_name, third.display_name),
        seat_kinds=(first.kind, second.kind, third.kind),
    )


def passed_in_hand_of(table: TableRecord) -> PassedInHand:
    """The record of the hand all three passed in: who sits as its last pass ends it and the games finished before."""
    return PassedInHand(**_seat_fields(table), after_game=len(table.game_list))


def bock_factor_of(table: TableRecord) -> int:
    """What the table's pending Bock rounds multiply the next game's list score by; 1 without Bock."""
    options = table.options.bock
    return 1 if options is None else bock_factor(table.bock, options.overlap)


def pushes_factor(pushes: int, options: TableOptions) -> int:
    """What `pushes` unseen pushes multiply a Ramsch's list score by at a table with these options; 1 without the
    rule.
    """
    ramsch = options.ramsch
    return 1 if ramsch is None or ramsch.pushing is None else push_factor(pushes, ramsch.pushing)


def list_entry_of(
    played: PlayedOut, table: TableRecord, doubling: Doubling | None, ending: GameEnding, ended_by: Position | None
) -> ListEntry:
    """The entry a finished game writes: its numbers come from the engine, its seats and its ending from the table.

    `ended_by` is the position whose give-up or throw-down ended the game, None for a game played out.

    A Bock game multiplies its list score by the table's Bock factor, and the words said double it after that; a table
    without Kontra has no doubling.
    """
    # Play starts only after the declaration, and the store writes the dealer with the hand.
    declaration = present(played.declared.declaration)
    seats = seats_from(present(table.dealer))
    valuation = value_of(played, played.declared.bid)
    settlement = settle(played, played.declared.bid)
    if table.options.bock is not None:
        settlement = bock_settlement(settlement, table.bock, table.options.bock.overlap)
    if doubling is not None:
        settlement = doubled_settlement(settlement, doubling)
    return ListEntry(
        **_seat_fields(table),
        declarer_seat=seats[played.declared.declarer],
        declaration=declaration,
        schneider=valuation.schneider,
        schwarz=valuation.schwarz,
        matadors=valuation.matadors,
        won=settlement.won,
        bid=played.declared.bid,
        game_value=valuation.value,
        settled_value=settlement.value,
        score=settlement.score,
        declarer_points=played.declarer_points,
        kontra_word=None if doubling is None else doubling.last_word,
        bock_factor=bock_factor_of(table),
        ending=ending,
        ended_by_seat=None if ended_by is None else seats[ended_by],
        demanded=played.demanded,
    )


def ramsch_entry_of(played: RamschPlayedOut, table: TableRecord) -> RamschEntry:
    """The entry a Ramsch writes: the engine reckons it by the table's Ramsch options and the Bock factor the Ramsch
    ran under times the factor of its pushes, the table gives the seats. The stage's steps are read before the hand's
    progress goes.
    """
    # A Ramsch is played only at a table that plays one, and the store writes the dealer with the hand.
    ramsch, dealer = present(table.options.ramsch), present(table.dealer)
    factor = bock_factor_of(table)
    stage = pushing_of(table)
    pushes = 0 if stage is None else stage.pushes
    reckoning = reckon_ramsch(played, ramsch.reckoning, multiplier=factor * pushes_factor(pushes, table.options))
    positions = positions_from(dealer)
    seats = seats_from(dealer)
    points = tuple(reckoning.counted_points[positions[seat]] for seat in SEATS)
    scores = tuple(reckoning.gains[positions[seat]] for seat in SEATS)
    return RamschEntry(
        **_seat_fields(table),
        seat_points=(points[0], points[1], points[2]),
        seat_scores=(scores[0], scores[1], scores[2]),
        durchmarsch_seat=None if reckoning.durchmarsch is None else seats[reckoning.durchmarsch],
        jungfrau=reckoning.jungfrau,
        bock_factor=factor,
        pushes=pushes,
    )


def _reach_of(options: TableOptions) -> KontraReach:
    """What the doubling of the standings follows; a table without Kontra has no word to double by."""
    return KontraReach.KONTRA_RE if options.kontra is None else options.kontra.reach


@dataclass(frozen=True)
class SeatGain:
    """What a game adds to one chair's total."""

    seat: int
    gain: int
    won: bool


@dataclass(frozen=True)
class Standing:
    """One account's place at the end of a series, named as the list last seated it; None if no name was stored. `seat`
    and `kind` are the chair and the kind of occupant the list last seated the account as; the kind is None for a game
    stored before kinds were kept.
    """

    account_id: str
    display_name: str | None
    seat: int
    kind: OccupantKind | None
    total: int
    won: int
    lost: int
    place: int


@dataclass(frozen=True)
class KontraStep:
    """One word said in the game and the factor the score had after it."""

    word: Word
    factor: int


@dataclass(frozen=True)
class KontraResult:
    """The words said in the game in the order they were said, each with its factor; the last one made the score."""

    steps: tuple[KontraStep, ...]


@dataclass(frozen=True)
class ResultView:
    """The last game's result while it stands, the same for every viewer; it names no account and no card. `seat_names`
    are the names the seats had at the game's end (None for an entry stored before they were kept). `demanded` is the
    level the declarer's refusals of a give-up raised, beside the declaration's announcement.
    """

    ordinal: int
    seat_names: tuple[str | None, str | None, str | None]
    declarer_seat: int
    declaration: Declaration
    schneider: bool
    schwarz: bool
    matadors: Matadors | None
    base_value: int | None
    levels: tuple[Level, ...]
    multiplier: int | None
    list_bonus: int
    announcement_missed: bool
    won: bool
    doubled: bool
    overbid: bool
    bid: int
    game_value: int
    settled_value: int
    score: int
    declarer_points: int
    opponents_points: int
    gains: tuple[SeatGain, ...]
    kontra: KontraResult | None
    bock_factor: int
    ending: GameEnding
    ended_by_seat: int | None
    demanded: Announcement


@dataclass(frozen=True)
class RamschSeatResult:
    """What one seat counted and scored in a Ramsch."""

    seat: int
    points: int
    score: int


@dataclass(frozen=True)
class RamschResultView:
    """The last Ramsch's result while it stands, the same for every viewer; it names no account and no card. `pushes`
    is how often the skat was pushed on unseen and `push_factor` what that made of the scores, beside the Bock factor;
    a Durchmarsch the table scores flat took no push, so its `push_factor` is 1. `divided_by_ten` says the loser's
    eyes were divided by ten before the factors, as the table scores them. `seat_names` are the names the seats had at
    the game's end (None for an entry stored before they were kept).
    """

    ordinal: int
    seat_names: tuple[str | None, str | None, str | None]
    seats: tuple[RamschSeatResult, ...]
    loser_seats: tuple[int, ...]
    durchmarsch_seat: int | None
    jungfrau: bool
    bock_factor: int
    pushes: int
    push_factor: int
    divided_by_ten: bool


def _reckoning_of(entry: ListEntry, reach: KontraReach) -> Reckoning:
    settlement = Settlement(won=entry.won, value=entry.settled_value, score=entry.score)
    return doubled_reckoning(settlement, entry.kontra_word, reach)


def _kontra_result_of(last_word: Word) -> KontraResult:
    return KontraResult(tuple(KontraStep(word, word.factor) for word in last_word.said_through))


def _gains(entry: GameEntry, reach: KontraReach) -> tuple[SeatGain, ...]:
    """What the game adds to each seat's total; a Ramsch's gains are its seat scores, whatever the table's Kontra
    reach, and only a Durchmarsch that wins is a won game.
    """
    if isinstance(entry, RamschEntry):
        return tuple(SeatGain(seat, entry.seat_scores[seat - 1], won=entry.durchmarsch_seat == seat) for seat in SEATS)
    reckoning = _reckoning_of(entry, reach)
    return tuple(
        SeatGain(
            seat,
            reckoning.declarer if seat == entry.declarer_seat else reckoning.each_opponent,
            won=entry.won == (seat == entry.declarer_seat),
        )
        for seat in SEATS
    )


def _declarer_of(hand: GameEntry | PassedInHand) -> str | None:
    """The account that declared the hand, None for a Ramsch and a passed-in hand."""
    return hand.seat_accounts[hand.declarer_seat - 1] if isinstance(hand, ListEntry) else None


def _hands_as_played(played: PlayedSeries) -> tuple[GameEntry | PassedInHand, ...]:
    """The series' games and passed-in hands in the order played: a passed-in hand stands behind its `after_game`-th
    game, several behind one game in their stored order.
    """
    games = ((number, 0, entry) for number, entry in enumerate(played.game_list, 1))
    passed_in = ((hand.after_game, 1, hand) for hand in played.passed_in_hands)
    return tuple(hand for _, _, hand in sorted((*games, *passed_in), key=itemgetter(0, 1)))


def _bookings_of(played: PlayedSeries) -> Counter[str]:
    """What the series' Baguettes take from each account that earned one, a negative number; empty without the
    variant.
    """
    options = played.options.baguette
    bookings: Counter[str] = Counter()
    if options is None:
        return bookings
    hands = (CountedHand(hand.seat_accounts, _declarer_of(hand)) for hand in _hands_as_played(played))
    for baguette in walk_baguettes(hands).baguettes:
        bookings[baguette.person] -= options.penalty
    return bookings


def holds_booking(played: PlayedSeries) -> bool:
    """Whether anyone earned a Baguette in the series."""
    return bool(_bookings_of(played))


def _totals(played: PlayedSeries, bookings: Counter[str]) -> Counter[str]:
    reach = _reach_of(played.options)
    totals: Counter[str] = Counter()
    for entry in played.game_list:
        for gain in _gains(entry, reach):
            totals[entry.seat_accounts[gain.seat - 1]] += gain.gain
    for account_id, points in bookings.items():
        totals[account_id] += points
    return totals


def totals_of(played: PlayedSeries) -> Counter[str]:
    """What each account has gained over the series, on whichever chair it held in each hand, its Baguettes taken off.

    It holds every account with a line, a game or a booking, and counts 0 for every other one.
    """
    return _totals(played, _bookings_of(played))


def _standing_without_place(
    account_id: str, last: GameEntry | PassedInHand, total: int, game_list: tuple[GameEntry, ...]
) -> Standing:
    """Named and seated as `last`, the last hand that seated the account, has it. Won and lost count the games the
    account declared; a Ramsch and a passed-in hand have no declarer.
    """
    declared = [entry for entry in game_list if isinstance(entry, ListEntry) and _declarer_of(entry) == account_id]
    won = sum(entry.won for entry in declared)
    index = last.seat_accounts.index(account_id)
    return Standing(
        account_id,
        last.seat_names[index],
        index + 1,
        last.seat_kinds[index],
        total,
        won,
        len(declared) - won,
        place=0,
    )


def _rank_key(standing: Standing) -> tuple[int, int, int]:
    return -standing.total, -standing.won, standing.lost


def standings_of(played: PlayedSeries) -> tuple[Standing, ...]:
    """Every account a game or a passed-in hand of the series seated, ranked by total, then more games won, then fewer
    lost as declarer; nobody while the series holds neither a finished game nor a booking.

    Accounts with all three equal share a place, and the next place counts everyone above it.
    """
    bookings = _bookings_of(played)
    if not (played.game_list or bookings):
        return ()
    totals = _totals(played, bookings)
    last_seated = {account: hand for hand in _hands_as_played(played) for account in hand.seat_accounts}
    standings = sorted(
        (
            _standing_without_place(account, last, totals[account], played.game_list)
            for account, last in last_seated.items()
        ),
        key=_rank_key,
    )
    keys = [_rank_key(each) for each in standings]
    return tuple(replace(each, place=1 + sum(key < _rank_key(each) for key in keys)) for each in standings)


def result_view_of(table: TableRecord) -> ResultView | RamschResultView | None:
    """The list's last entry while its result is pending, numbered by its place in the list; None otherwise."""
    if not result_pending(table):
        return None
    entry = table.game_list[-1]
    ordinal = len(table.game_list)
    if isinstance(entry, RamschEntry):
        ramsch = table.options.ramsch
        rules = None if ramsch is None else ramsch_rules_of(ramsch.reckoning, swept=entry.durchmarsch_seat is not None)
        return RamschResultView(
            ordinal=ordinal,
            seat_names=entry.seat_names,
            seats=tuple(
                RamschSeatResult(seat, entry.seat_points[seat - 1], entry.seat_scores[seat - 1]) for seat in SEATS
            ),
            loser_seats=entry.loser_seats,
            durchmarsch_seat=entry.durchmarsch_seat,
            jungfrau=entry.jungfrau,
            bock_factor=entry.bock_factor,
            pushes=entry.pushes,
            push_factor=pushes_factor(entry.pushes, table.options) if rules is None or rules.multiplied else 1,
            divided_by_ten=rules is not None and rules.divided_by_ten,
        )
    breakdown = entry.breakdown
    reach = _reach_of(table.options)
    reckoning = _reckoning_of(entry, reach)
    return ResultView(
        ordinal=ordinal,
        seat_names=entry.seat_names,
        declarer_seat=entry.declarer_seat,
        declaration=entry.declaration,
        schneider=entry.schneider,
        schwarz=entry.schwarz,
        matadors=entry.matadors,
        base_value=breakdown.base_value,
        levels=breakdown.levels,
        multiplier=breakdown.multiplier,
        list_bonus=reckoning.declarer - entry.score,
        announcement_missed=announcement_missed(entry.announcement, won=entry.won, overbid=entry.overbid),
        won=entry.won,
        doubled=not entry.won,
        overbid=entry.overbid,
        bid=entry.bid,
        game_value=entry.game_value,
        settled_value=entry.settled_value,
        score=entry.score,
        declarer_points=entry.declarer_points,
        opponents_points=entry.opponents_points,
        gains=_gains(entry, reach),
        kontra=None if entry.kontra_word is None else _kontra_result_of(entry.kontra_word),
        bock_factor=entry.bock_factor,
        ending=entry.ending,
        ended_by_seat=entry.ended_by_seat,
        demanded=entry.demanded,
    )


@dataclass(frozen=True)
class SeriesEntryView:
    """One finished game in the table's list, the same for every viewer: its place, its declarer by the name and kind
    stored with the game (None for an entry stored before they were kept) and the seat he sat in, the game, its
    levels, its value, the declarer's gain or loss and the card points he is credited with. `demanded` is the level the
    declarer's refusals of a give-up raised, beside the declaration's announcement. It names no account and no card.
    """

    number: int
    declarer_name: str | None
    declarer_seat: int
    declarer_kind: OccupantKind | None
    declaration: Declaration
    levels: tuple[Level, ...]
    settled_value: int
    score: int
    declarer_points: int
    kontra_word: Word | None
    bock_factor: int
    demanded: Announcement


@dataclass(frozen=True)
class RamschSeriesSeat:
    """One seat of a Ramsch's row: the name and kind stored with the game (None for an entry stored before they were
    kept) and the seat's list score.
    """

    name: str | None
    kind: OccupantKind | None
    score: int


@dataclass(frozen=True)
class RamschSeriesEntryView:
    """One finished Ramsch in the table's list, the same for every viewer: its place, each seat's stored name and
    score, the seats that lost, the seat that took all ten tricks and won by it, whether a Jungfrau doubled the
    loser's score, and how often the skat was pushed on unseen with the factor that made of the scores. It names no
    account and no card.
    """

    number: int
    seats: tuple[RamschSeriesSeat, ...]
    loser_seats: tuple[int, ...]
    durchmarsch_seat: int | None
    jungfrau: bool
    bock_factor: int
    pushes: int
    push_factor: int


def _series_entry_view_of(
    number: int, entry: GameEntry, options: TableOptions
) -> SeriesEntryView | RamschSeriesEntryView:
    if isinstance(entry, RamschEntry):
        return RamschSeriesEntryView(
            number=number,
            seats=tuple(
                RamschSeriesSeat(name, kind, score)
                for name, kind, score in zip(entry.seat_names, entry.seat_kinds, entry.seat_scores, strict=True)
            ),
            loser_seats=entry.loser_seats,
            durchmarsch_seat=entry.durchmarsch_seat,
            jungfrau=entry.jungfrau,
            bock_factor=entry.bock_factor,
            pushes=entry.pushes,
            push_factor=pushes_factor(entry.pushes, options),
        )
    return SeriesEntryView(
        number=number,
        declarer_name=entry.seat_names[entry.declarer_seat - 1],
        declarer_seat=entry.declarer_seat,
        declarer_kind=entry.seat_kinds[entry.declarer_seat - 1],
        declaration=entry.declaration,
        levels=entry.levels,
        settled_value=entry.settled_value,
        score=entry.score,
        declarer_points=entry.declarer_points,
        kontra_word=entry.kontra_word,
        bock_factor=entry.bock_factor,
        demanded=entry.demanded,
    )


def series_list_view_of(played: PlayedSeries) -> tuple[SeriesEntryView | RamschSeriesEntryView, ...]:
    """One row per finished game of the series, numbered from 1 in the order played."""
    return tuple(
        _series_entry_view_of(number, entry, played.options) for number, entry in enumerate(played.game_list, 1)
    )
