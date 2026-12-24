from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from skat.engine.bidding import Bid, Pass
from skat.engine.cards import DECK, Card
from skat.engine.deal import Deal, Position, positions_from
from skat.engine.declaration import Announcement, Declaration, Declare
from skat.engine.games import GameKind
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.engine.tricks import TRICKS_IN_A_GAME, CardPlayed
from skat.engine.value import Matadors
from skat.table.acts import Act, step_slot_of
from skat.table.game_cards import GameCards, SeatedCard
from skat.table.game_list import (
    GameEnding,
    GameEntry,
    ListEntry,
    PassedInHand,
    RamschEntry,
    series_list_view_of,
    standings_of,
)
from skat.table.hand_state import game_of
from skat.table.playing import card_played
from skat.table.records import (
    Chair,
    EndProposal,
    EntryTraces,
    GiveUpAsked,
    GiveUpOptions,
    HandProgress,
    Occupant,
    OccupantKind,
    PlayedSeries,
    Series,
    ShorteningAsked,
    TableId,
    TableOptions,
    TableRecord,
)
from tests.support.seated_tables import a_table

if TYPE_CHECKING:
    from collections.abc import Iterable

CARDS_IN_A_GAME = TRICKS_IN_A_GAME * len(Position)
HERZ_HAND = Declare(GameKind.HERZ, hand=True, ouvert=False, announcement=Announcement.NONE)
ANNA_BEN_CLEO = ("account-anna", "account-ben", "account-cleo")
OFFERS = TableOptions(give_up=GiveUpOptions(refusing_costs_schneider=True))
# How the window tells the deal that `table_in` seats and, alike, the known deal of `with_known_deal` in
# `tests/support/payload_cards.py`: seat 2 deals, each position reads its own ten cards
# and SKAT_TEXT is the skat the taker reads.
SEATING = "seat 2 is the dealer; seat 3 is forehand, seat 1 is middlehand, seat 2 is rearhand"
DEALT = {
    Position.FOREHAND: (
        "seat 3",
        "kreuz seven, kreuz eight, kreuz nine, kreuz ten, kreuz jack, kreuz queen, kreuz king, kreuz ace, "
        "pik seven, pik eight",
    ),
    Position.MIDDLEHAND: (
        "seat 1",
        "pik nine, pik ten, pik jack, pik queen, pik king, pik ace, herz seven, herz eight, herz nine, herz ten",
    ),
    Position.REARHAND: (
        "seat 2",
        "herz jack, herz queen, herz king, herz ace, karo seven, karo eight, karo nine, karo ten, karo jack, "
        "karo queen",
    ),
}
SKAT_TEXT = "karo king, karo ace"


def declared_herz_hand() -> HandProgress:
    """The middlehand won at 18 and declared a Herz Hand game; forehand leads."""
    return HandProgress(
        auction=(Bid(Position.MIDDLEHAND, 18), Pass(Position.FOREHAND), Pass(Position.REARHAND)),
        declaring=(HERZ_HAND,),
    )


def table_in(progress: HandProgress, options: TableOptions | None = None) -> TableRecord:
    """Seat 2 deals: seat 3 is forehand, seat 1 middlehand and seat 2 rearhand, each on the account named by its
    position, in the hand of `progress`.
    """
    dealer = 2
    seats = {position: seat for seat, position in positions_from(dealer).items()}
    chairs = tuple(
        Chair(seats[position], Occupant(f"account-{position.name.lower()}", position.name, OccupantKind.PERSON))
        for position in (Position.MIDDLEHAND, Position.REARHAND, Position.FOREHAND)
    )
    deal = Deal(forehand=DECK[0:10], middlehand=DECK[10:20], rearhand=DECK[20:30], skat=DECK[30:32])
    return a_table(
        table_id=TableId("0123456789abcdef0123456789abcdef"),
        version=7,
        chairs=chairs,
        dealer=dealer,
        hand=deal,
        progress=progress,
        options=options,
    )


def a_hand_with_an_open_chair_and_the_others_yes(*, her_agent_alone_sits: bool) -> TableRecord:
    """The middlehand's account at seat 1, or her agent Haydn in its place, the rearhand at seat 2 and seat 3 open;
    seat 2 said yes to aborting.
    """
    record = table_in(HandProgress(abort_yes=frozenset({2})))
    haydn = Occupant("account-haydn", "Haydn", OccupantKind.AGENT, "account-middlehand")
    chairs = tuple(
        replace(chair, occupant=haydn if her_agent_alone_sits and chair.seat == 1 else chair.occupant)
        if chair.seat != 3
        else replace(chair, occupant=None)
        for chair in record.chairs
    )
    return replace(record, chairs=chairs)


def a_whole_game(table: TableRecord) -> tuple[CardPlayed, ...]:
    """All thirty cards, each the first in deck order the engine accepts from the player on turn, of the declared
    game or of the Ramsch the table plays.
    """
    state = game_of(table)
    plays = []
    while state.result is None:
        position = state.turn
        accepted = next(
            each
            for each in DECK
            if each in state.hands[position] and card_played(state, position, each).refusal is None
        )
        state = card_played(state, position, accepted).state
        plays.append(CardPlayed(position, accepted))
    return tuple(plays)


def before_the_last_card(table: TableRecord) -> tuple[TableRecord, CardPlayed]:
    """The table declared as a Herz Hand game and holding every card but the last, and that last card."""
    declared = replace(table, progress=declared_herz_hand())
    plays = a_whole_game(declared)
    return replace(declared, progress=replace(declared.progress, plays=plays[:-1])), plays[-1]


def an_entry(seat_accounts: tuple[str, str, str] = ANNA_BEN_CLEO) -> ListEntry:
    return ListEntry(
        seat_accounts=seat_accounts,
        seat_names=("Anna", "Ben", "Cleo"),
        seat_kinds=(OccupantKind.PERSON,) * 3,
        declarer_seat=1,
        declaration=Declaration(GameKind.KREUZ, hand=False, ouvert=False, announcement=Announcement.NONE),
        schneider=False,
        schwarz=False,
        matadors=Matadors(mit=True, count=2),
        won=True,
        bid=18,
        game_value=36,
        settled_value=36,
        score=36,
        declarer_points=78,
        kontra_word=None,
        bock_factor=1,
        ending=GameEnding.PLAYED_OUT,
        ended_by_seat=None,
    )


def after_a_game(record: TableRecord, entry: GameEntry, *ready_seats: int) -> TableRecord:
    """The seated table as a game's last card leaves it: `entry` seated at the table's chairs ends its list."""
    seat_accounts = tuple(chair.occupant.account_id for chair in record.chairs)
    chairs = tuple(replace(chair, ready=chair.seat in ready_seats) for chair in record.chairs)
    seat_kinds = tuple(chair.occupant.kind for chair in record.chairs)
    listed = replace(entry, seat_accounts=seat_accounts, seat_kinds=seat_kinds)
    return replace(record, chairs=chairs, hand=None, progress=HandProgress(), game_list=(*record.game_list, listed))


def a_listed_game(entry: GameEntry) -> TableRecord:
    """The table whose one finished game is `entry`, with the middlehand at seat 1."""
    return after_a_game(table_in(HandProgress()), entry)


def after_the_first_game(record: TableRecord, *ready_seats: int) -> TableRecord:
    """The seated table as the thirtieth card leaves it, with `ready_seats` having tapped „Weiter“."""
    return after_a_game(replace(record, game_list=()), an_entry(), *ready_seats)


def a_ramsch_entry(
    seat_scores: tuple[int, int, int] = (-47, 0, 0), seat_accounts: tuple[str, str, str] = ANNA_BEN_CLEO
) -> RamschEntry:
    return RamschEntry(
        seat_accounts=seat_accounts,
        seat_names=("Anna", "Ben", "Cleo"),
        seat_kinds=(OccupantKind.PERSON,) * 3,
        seat_points=(47, 40, 33),
        seat_scores=seat_scores,
        durchmarsch_seat=None,
        jungfrau=False,
        bock_factor=1,
        pushes=0,
    )


END_ASKED_AT = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)
SAT_AT = datetime(2026, 11, 19, 12, 5, tzinfo=UTC)


def an_end_proposal(proposer: int, *others: int) -> EndProposal:
    """The proposal of `proposer`, with the yes of each of `others`, made at `END_ASKED_AT`."""
    return EndProposal(proposer, frozenset({proposer, *others}), END_ASKED_AT)


def between_games(*ready_seats: int, series: Series | None = None, proposal: EndProposal | None = None) -> TableRecord:
    """The seated table after its first game, with `ready_seats` having tapped „Weiter“, in a series of 12 games at its
    first game unless `series` says another, and `proposal` as the early end proposed in it.
    """
    table = after_the_first_game(table_in(HandProgress()), *ready_seats)
    return replace(table, series=series or replace(Series(12, 1), end_proposal=proposal))


def asked_by_the_declarer(declined_by: Position | None = None) -> TableRecord:
    """The declared Herz Hand game where the declarer asked the opponents to give up, `declined_by` having declined."""
    table = table_in(declared_herz_hand())
    asked = GiveUpAsked(Position.MIDDLEHAND, declined_by)
    return replace(table, progress=replace(table.progress, give_up=asked))


def asked_to_shorten(agreed_by: Position | None = None) -> TableRecord:
    """The declared Herz Hand game where the declarer asked the opponents to shorten it, `agreed_by` having agreed."""
    table = table_in(declared_herz_hand())
    asked = ShorteningAsked(Position.MIDDLEHAND, Announcement.NONE, agreed_by)
    return replace(table, progress=replace(table.progress, give_up=asked))


def asked_by_an_opponent(
    opponent: Position = Position.FOREHAND,
    options: TableOptions | None = None,
    *,
    open_play: bool = False,
    offer: bool = False,
) -> TableRecord:
    """The declared Herz Hand game where `opponent` gave up at a table whose partner must agree, and his partner has
    not answered, or where he played open wrongly and the declarer has not answered, or where his give-up is an offer
    the declarer has not answered.
    """
    options = options or TableOptions()
    if offer:
        options = replace(options, give_up=replace(options.give_up, refusing_costs_schneider=True))
    elif not open_play:
        options = replace(options, give_up=replace(options.give_up, partner_agrees=True))
    table = table_in(declared_herz_hand(), options)
    asked = GiveUpAsked(opponent, open_play=open_play, offer=offer)
    return replace(table, progress=replace(table.progress, give_up=asked))


def with_agents(record: TableRecord, *seats: int, owner_account: str | None = None) -> TableRecord:
    """The table where the occupants of `seats` are agents, each working for `owner_account` when it is given."""
    chairs = tuple(
        replace(chair, occupant=replace(chair.occupant, kind=OccupantKind.AGENT, owner_account=owner_account))
        if chair.seat in seats
        else chair
        for chair in record.chairs
    )
    return replace(record, chairs=chairs)


def a_game_cards(laid_skat: tuple[Card, ...] = ()) -> GameCards:
    """The cards of a played-out game on the deck as dealt to seats 1 to 3: seat 1 put the skat away, and each trick
    is led by seat 1 and holds the next card of each hand; `laid_skat` is the skat as it lay when it lay otherwise.
    """
    hands = (DECK[0:10], DECK[10:20], DECK[20:30])
    skat = DECK[30:32]
    tricks = tuple(
        tuple(SeatedCard(seat, hand[number]) for seat, hand in enumerate(hands, start=1)) for number in range(10)
    )
    return GameCards(
        hands=hands,
        skat=skat,
        put_away=tuple(SeatedCard(1, card) for card in skat),
        tricks=tricks,
        laid_skat=laid_skat,
    )


def kontra_options(reach):
    return TableOptions(kontra=KontraOptions(KontraSayer.ANY_OPPONENT, reach, KontraDeadline.OWN_CARD))


def a_series(
    game_list: tuple[GameEntry, ...] = (),
    passed_in_hands: tuple[PassedInHand, ...] = (),
    options: TableOptions | None = None,
) -> PlayedSeries:
    """A first series of `game_list` and `passed_in_hands` under `options`, the official rules by default."""
    return PlayedSeries(1, options or TableOptions(), game_list, passed_in_hands)


def a_passed_in_hand(
    after_game: int = 0,
    accounts: tuple[str, str, str] = ANNA_BEN_CLEO,
    names: tuple[str, str, str] = ("Anna", "Ben", "Cleo"),
) -> PassedInHand:
    return PassedInHand(
        seat_accounts=accounts, seat_names=names, seat_kinds=(OccupantKind.PERSON,) * 3, after_game=after_game
    )


def standing_rows(game_list, reach=KontraReach.KONTRA_RE):
    """Each standing of the list as its account, place, total, wins and losses, under `reach`."""
    series = a_series(game_list, options=kontra_options(reach))
    return [(each.account_id, each.place, each.total, each.won, each.lost) for each in standings_of(series)]


def list_rows_of(table: TableRecord):
    """The rows of a live table's list: the series it plays, read with the options it plays under."""
    return series_list_view_of(a_series(table.game_list, table.passed_in_hands, table.options))


def traces_on(version: str | None, acts: Iterable[Act], trace: str) -> EntryTraces:
    """The traces of a version entered in `version` and of `acts` entered in `trace`: each step's in its slot, and the
    hand's end's when one of the acts ends the hand.
    """
    slots = [step_slot_of(act) for act in acts]
    return EntryTraces(
        version, tuple((slot, trace) for slot in slots if slot is not None), trace if None in slots else None
    )
