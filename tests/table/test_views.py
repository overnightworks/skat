from dataclasses import replace

import pytest

from skat.engine.bidding import Awaiting, Bid, Pass
from skat.engine.cards import DECK, Card, Rank, Suit
from skat.engine.deal import Deal, Position
from skat.engine.declaration import Announcement, Declaration, Declare, PutBack, Stage, TakeSkat
from skat.engine.games import GameKind
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer, Word
from skat.engine.value import Matadors
from skat.table.game_list import GameEnding, ListEntry
from skat.table.records import (
    SERIES_LENGTH_MIN,
    BaguetteOptions,
    Chair,
    EndedTable,
    Ending,
    HandProgress,
    Occupant,
    OccupantKind,
    Series,
    TableId,
    TableOptions,
    TableRecord,
)
from skat.table.views import view_of
from tests.support.played_game import a_passed_in_hand, an_end_proposal
from tests.support.seated_tables import a_table

ANNA, BEN, CLEO, DORA = "account-anna", "account-ben", "account-cleo", "account-dora"
NOBODY_CONNECTED = frozenset[str]()

FOREHAND_CARDS = DECK[0:10]
MIDDLEHAND_CARDS = DECK[10:20]
REARHAND_CARDS = DECK[20:30]
KNOWN_DEAL = Deal(forehand=FOREHAND_CARDS, middlehand=MIDDLEHAND_CARDS, rearhand=REARHAND_CARDS, skat=DECK[30:32])


THREE_PASSES = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))


def seated_table(
    dealer: int | None = None, hand: Deal | None = None, steps: tuple[Pass | Bid, ...] = ()
) -> TableRecord:
    return a_table(version=5, dealer=dealer, hand=hand, progress=HandProgress(steps))


class TestChairPositions:
    @pytest.mark.parametrize(
        ("dealer", "positions"),
        [
            pytest.param(1, ["rearhand", "forehand", "middlehand"], id="dealer-1"),
            pytest.param(2, ["middlehand", "rearhand", "forehand"], id="dealer-2"),
            pytest.param(3, ["forehand", "middlehand", "rearhand"], id="dealer-3"),
        ],
    )
    def test_names_each_chairs_position_from_the_dealer_with_the_forehand_left_of_the_dealer(self, dealer, positions):
        view = view_of(seated_table(dealer, KNOWN_DEAL), ANNA, NOBODY_CONNECTED)

        assert [chair.hand.position.value for chair in view.chairs] == positions
        assert view.hand.dealer_seat == dealer

    def test_gives_every_chair_the_count_of_its_cards_and_the_hand_the_count_of_the_skat(self):
        view = view_of(seated_table(2, KNOWN_DEAL), ANNA, NOBODY_CONNECTED)

        assert [chair.hand.card_count for chair in view.chairs] == [10, 10, 10]
        assert view.hand.skat_count == 2


class TestOwnCards:
    @pytest.mark.parametrize(
        ("viewer", "cards"),
        [
            pytest.param(ANNA, MIDDLEHAND_CARDS, id="anna-middlehand"),
            pytest.param(BEN, REARHAND_CARDS, id="ben-rearhand"),
            pytest.param(CLEO, FOREHAND_CARDS, id="cleo-forehand"),
        ],
    )
    def test_gives_a_seated_viewer_only_the_cards_of_their_own_position(self, viewer, cards):
        view = view_of(seated_table(2, KNOWN_DEAL), viewer, NOBODY_CONNECTED)

        assert view.hand.own_cards == cards

    def test_gives_a_viewer_without_a_chair_no_card_but_every_count(self):
        view = view_of(seated_table(2, KNOWN_DEAL), DORA, frozenset({DORA}))

        assert view.hand.own_cards == ()
        assert [chair.hand.card_count for chair in view.chairs] == [10, 10, 10]
        assert [chair.hand.position.value for chair in view.chairs] == ["middlehand", "rearhand", "forehand"]
        assert view.hand.dealer_seat == 2

    def test_lists_the_own_cards_in_deck_order_whatever_order_the_deal_holds_them(self):
        shuffled = replace(KNOWN_DEAL, middlehand=tuple(reversed(MIDDLEHAND_CARDS)))

        view = view_of(seated_table(2, shuffled), ANNA, NOBODY_CONNECTED)

        assert view.hand.own_cards == (
            Card(Suit.PIK, Rank.NINE),
            Card(Suit.PIK, Rank.TEN),
            Card(Suit.PIK, Rank.JACK),
            Card(Suit.PIK, Rank.QUEEN),
            Card(Suit.PIK, Rank.KING),
            Card(Suit.PIK, Rank.ACE),
            Card(Suit.HERZ, Rank.SEVEN),
            Card(Suit.HERZ, Rank.EIGHT),
            Card(Suit.HERZ, Rank.NINE),
            Card(Suit.HERZ, Rank.TEN),
        )


class TestSkatStaysHidden:
    @pytest.mark.parametrize("viewer", [ANNA, BEN, CLEO, DORA])
    def test_no_viewer_gets_the_skats_cards_only_its_count(self, viewer):
        view = view_of(seated_table(2, KNOWN_DEAL), viewer, frozenset({DORA}))

        assert not set(view.hand.own_cards) & set(KNOWN_DEAL.skat)
        assert view.hand.skat_count == len(KNOWN_DEAL.skat)


class TestOccupantKind:
    def test_a_chair_says_who_sits_in_it_for_every_viewer_and_a_free_chair_says_nobody(self):
        agent = Chair(2, Occupant("account-ben", "Mozart", OccupantKind.AGENT))
        table = seated_table()
        table = replace(table, chairs=(table.chairs[0], agent, Chair(3, None)))

        views = [view_of(table, viewer, NOBODY_CONNECTED) for viewer in (ANNA, BEN, "account-watcher")]

        assert [[(c.occupant_name, c.occupant_kind) for c in view.chairs] for view in views] == [
            [("Anna", OccupantKind.PERSON), ("Mozart", OccupantKind.AGENT), (None, None)]
        ] * 3


class TestNoHand:
    def test_a_table_without_a_hand_has_no_hand_view_and_no_chair_hand(self):
        view = view_of(seated_table(), ANNA, NOBODY_CONNECTED)

        assert view.hand is None
        assert [chair.hand for chair in view.chairs] == [None, None, None]


class TestPassedIn:
    @pytest.mark.parametrize(("dealer", "next_seat"), [(1, 2), (2, 3), (3, 1)])
    def test_after_three_passes_says_passed_in_and_names_the_next_dealer(self, dealer, next_seat):
        view = view_of(seated_table(dealer, steps=THREE_PASSES), ANNA, NOBODY_CONNECTED)

        assert view.passed_in is not None
        assert view.passed_in.next_dealer_seat == next_seat

    def test_names_no_next_dealer_while_a_chair_is_free(self):
        table = seated_table(1, steps=THREE_PASSES)
        table = replace(table, chairs=(table.chairs[0], Chair(2, None), table.chairs[2]))

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert view.passed_in is not None
        assert view.passed_in.next_dealer_seat is None

    @pytest.mark.parametrize(
        "table",
        [
            pytest.param(seated_table(), id="never-dealt"),
            pytest.param(seated_table(1, KNOWN_DEAL), id="a-hand-runs"),
            pytest.param(seated_table(1, KNOWN_DEAL, THREE_PASSES), id="the-hand-still-on-the-table"),
            pytest.param(
                seated_table(1, steps=(Bid(Position.MIDDLEHAND, 18),)), id="the-auction-did-not-end-in-passes"
            ),
        ],
    )
    def test_says_nothing_of_a_passed_in_hand_otherwise(self, table):
        assert view_of(table, ANNA, NOBODY_CONNECTED).passed_in is None


def a_played_game() -> ListEntry:
    return ListEntry(
        seat_accounts=(ANNA, BEN, CLEO),
        seat_names=("Anna", "Ben", "Cleo"),
        seat_kinds=(OccupantKind.PERSON,) * 3,
        declarer_seat=2,
        declaration=Declaration(GameKind.HERZ, hand=True, ouvert=False, announcement=Announcement.NONE),
        schneider=False,
        schwarz=False,
        matadors=Matadors(mit=False, count=1),
        won=True,
        bid=18,
        game_value=30,
        settled_value=30,
        score=30,
        declarer_points=70,
        kontra_word=None,
        bock_factor=1,
        ending=GameEnding.PLAYED_OUT,
        ended_by_seat=None,
    )


class TestTheDoublingOfTheStandings:
    @pytest.mark.parametrize(
        ("reach", "declarer_total"),
        [
            pytest.param(KontraReach.KONTRA_RE, 110, id="the-list-score-alone"),
            pytest.param(KontraReach.KONTRA_RE_STANDINGS, 160, id="the-fifty-too"),
        ],
    )
    def test_the_chair_totals_and_the_series_standings_count_the_fifty_by_the_reach(self, reach, declarer_total):
        options = TableOptions(kontra=KontraOptions(KontraSayer.ANY_OPPONENT, reach, KontraDeadline.OWN_CARD))
        doubled = replace(a_played_game(), kontra_word=Word.KONTRA, score=60)
        table = replace(
            seated_table(1),
            options=options,
            game_list=(doubled,),
            series=Series(SERIES_LENGTH_MIN, SERIES_LENGTH_MIN),
        )

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert [chair.total for chair in view.chairs] == [0, declarer_total, 0]
        assert view.series.standings[0].total == declarer_total


class TestResult:
    def test_after_a_played_game_every_viewer_gets_the_same_result_and_no_passed_in(self):
        table = replace(seated_table(1), game_list=(a_played_game(),))

        views = [view_of(table, viewer, frozenset({DORA})) for viewer in (ANNA, BEN, CLEO, DORA)]

        assert views[0].result is not None
        assert [view.result for view in views] == [views[0].result] * 4
        assert [view.passed_in for view in views] == [None] * 4

    @pytest.mark.parametrize(
        "table",
        [
            pytest.param(seated_table(1, steps=THREE_PASSES), id="a-pass-in"),
            pytest.param(replace(seated_table(1, KNOWN_DEAL), game_list=(a_played_game(),)), id="the-next-hand-runs"),
        ],
    )
    def test_there_is_none_otherwise(self, table):
        assert view_of(table, ANNA, NOBODY_CONNECTED).result is None

    def test_a_pass_in_after_a_played_game_says_passed_in_and_shows_no_result(self):
        table = replace(seated_table(1, steps=THREE_PASSES), game_list=(a_played_game(),))

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert (view.passed_in is not None, view.result) == (True, None)


class TestReadyMarks:
    def test_every_viewer_sees_which_chairs_are_ready(self):
        table = replace(seated_table(1), game_list=(a_played_game(),))
        marked = replace(table, chairs=tuple(replace(chair, ready=chair.seat != 2) for chair in table.chairs))

        views = [view_of(marked, viewer, frozenset({DORA})) for viewer in (ANNA, BEN, CLEO, DORA)]

        assert [[chair.ready for chair in view.chairs] for view in views] == [[True, False, True]] * 4


class TestAuctionInTheHand:
    def test_a_running_hand_carries_the_auction_for_its_viewer(self):
        view = view_of(seated_table(2, KNOWN_DEAL), ANNA, NOBODY_CONNECTED)

        assert view.hand.auction.awaiting is Awaiting.BID
        assert view.hand.auction.values != ()

    def test_a_viewer_whose_turn_it_is_not_gets_no_value_to_name(self):
        view = view_of(seated_table(2, KNOWN_DEAL), BEN, NOBODY_CONNECTED)

        assert view.hand.auction.values == ()


def middlehand_won(*steps) -> HandProgress:
    won = (Bid(Position.MIDDLEHAND, 18), Pass(Position.FOREHAND), Pass(Position.REARHAND))
    return HandProgress(auction=won, declaring=tuple(steps))


class TestDeclaringInTheHand:
    def test_a_hand_with_no_declarer_has_no_declaring(self):
        view = view_of(seated_table(2, KNOWN_DEAL), ANNA, NOBODY_CONNECTED)

        assert view.hand.declaring is None

    def test_the_declarers_twelve_are_listed_in_deck_order_after_the_take(self):
        shuffled = replace(KNOWN_DEAL, middlehand=tuple(reversed(MIDDLEHAND_CARDS)))
        table = replace(seated_table(2, shuffled), progress=middlehand_won(TakeSkat()))

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert view.hand.own_cards == (*MIDDLEHAND_CARDS, *KNOWN_DEAL.skat)
        assert view.hand.skat_count == 0
        assert view.hand.declaring.stage is Stage.DISCARDING

    @pytest.mark.parametrize(
        ("viewer", "named"),
        [
            pytest.param(ANNA, KNOWN_DEAL.skat, id="the-declarer"),
            pytest.param(BEN, (), id="an-opponent"),
            pytest.param(CLEO, (), id="the-other-opponent"),
            pytest.param(DORA, (), id="a-watcher"),
        ],
    )
    def test_only_the_declarer_is_named_the_cards_he_took_from_the_skat(self, viewer, named):
        table = replace(seated_table(2, KNOWN_DEAL), progress=middlehand_won(TakeSkat()))

        view = view_of(table, viewer, frozenset({DORA}))

        assert view.hand.from_skat == named

    def test_the_cards_from_the_skat_are_listed_in_deck_order(self):
        shuffled = replace(KNOWN_DEAL, skat=tuple(reversed(KNOWN_DEAL.skat)))
        table = replace(seated_table(2, shuffled), progress=middlehand_won(TakeSkat()))

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert view.hand.from_skat == KNOWN_DEAL.skat

    @pytest.mark.parametrize(
        "steps",
        [
            pytest.param((), id="before-the-take"),
            pytest.param((TakeSkat(), PutBack(MIDDLEHAND_CARDS[:2])), id="once-two-dealt-cards-lie-back"),
            pytest.param((TakeSkat(), PutBack(KNOWN_DEAL.skat)), id="once-the-skat-lies-back"),
            pytest.param(
                (Declare(GameKind.GRAND, hand=True, ouvert=False, announcement=Announcement.NONE),), id="in-a-hand-game"
            ),
        ],
    )
    def test_the_declarer_is_named_no_card_from_the_skat_but_while_he_holds_twelve(self, steps):
        table = replace(seated_table(2, KNOWN_DEAL), progress=middlehand_won(*steps))

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert view.hand.from_skat == ()

    def test_the_declarers_open_cards_are_listed_in_deck_order(self):
        shuffled = replace(KNOWN_DEAL, middlehand=tuple(reversed(MIDDLEHAND_CARDS)))
        ouvert = Declare(GameKind.GRAND, hand=True, ouvert=True, announcement=Announcement.SCHWARZ)
        table = replace(seated_table(2, shuffled), progress=middlehand_won(ouvert))

        view = view_of(table, BEN, NOBODY_CONNECTED)

        assert view.hand.declaring.open_cards == MIDDLEHAND_CARDS


class TestChairTotals:
    def test_every_occupied_chair_carries_its_persons_total_the_same_for_every_viewer(self):
        table = replace(seated_table(1), game_list=(a_played_game(), a_played_game()))

        views = [view_of(table, viewer, NOBODY_CONNECTED) for viewer in (ANNA, BEN, DORA)]

        assert [[chair.total for chair in view.chairs] for view in views] == [[0, 160, 0]] * 3

    def test_no_chair_carries_a_total_while_a_table_without_a_series_has_an_empty_list(self):
        table = seated_table(1)

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert [chair.total for chair in view.chairs] == [None, None, None]

    @pytest.mark.parametrize(
        "hand_state",
        [
            pytest.param({}, id="no-hand"),
            pytest.param({"hand": KNOWN_DEAL}, id="hand-running"),
            pytest.param({"steps": THREE_PASSES}, id="hand-passed-in"),
        ],
    )
    @pytest.mark.parametrize(
        ("number", "expected"),
        [pytest.param(1, None, id="first-series"), pytest.param(2, 0, id="later-series")],
    )
    def test_a_chair_total_before_a_series_first_result_reads_null_in_the_first_series_and_zero_in_a_later_one(
        self, hand_state, number, expected
    ):
        table = replace(seated_table(1, **hand_state), series=Series(12, 1, number=number))

        views = [view_of(table, viewer, NOBODY_CONNECTED) for viewer in (ANNA, BEN, DORA)]

        assert [[chair.total for chair in view.chairs] for view in views] == [[expected] * 3] * 3

    @pytest.mark.parametrize(
        ("hands", "expected"),
        [pytest.param(8, None, id="no-booking"), pytest.param(9, -50, id="a-booking")],
    )
    def test_a_booking_counts_as_a_first_line_in_a_first_series_of_passed_in_hands(self, hands, expected):
        table = replace(
            seated_table(1),
            options=TableOptions(baguette=BaguetteOptions()),
            passed_in_hands=tuple(a_passed_in_hand() for _ in range(hands)),
        )

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert [chair.total for chair in view.chairs] == [expected] * 3

    def test_a_free_chair_carries_none_in_a_later_series(self):
        table = seated_table(1)
        table = replace(
            table, chairs=(table.chairs[0], table.chairs[1], Chair(3, None)), series=Series(12, 1, number=2)
        )

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert [chair.total for chair in view.chairs] == [0, 0, None]

    def test_a_free_chair_carries_none_and_a_newcomer_starts_at_zero(self):
        table = seated_table(1)
        newcomer = Chair(2, Occupant(DORA, "Dora", OccupantKind.PERSON))
        table = replace(table, chairs=(table.chairs[0], newcomer, Chair(3, None)), game_list=(a_played_game(),))

        view = view_of(table, ANNA, NOBODY_CONNECTED)

        assert [chair.total for chair in view.chairs] == [0, 0, None]


class TestEndProposalInTheSeries:
    def test_a_standing_proposal_shows_its_seats_to_every_viewer(self):
        table = replace(seated_table(2), series=Series(12, 2, end_proposal=an_end_proposal(1, 3)))

        views = [view_of(table, viewer, NOBODY_CONNECTED).series for viewer in (ANNA, BEN, DORA)]

        assert [view.end_proposal for view in views] == [an_end_proposal(1, 3)] * 3

    def test_an_early_end_is_over_with_no_proposal_below_the_game_count(self):
        table = replace(seated_table(2), series=Series(12, 2, ended_early=True))

        series = view_of(table, ANNA, NOBODY_CONNECTED).series

        assert (series.over, series.game_number, series.game_count, series.end_proposal) == (True, 2, 12, None)
        assert series.standings == ()


class TestOptions:
    def test_an_ended_table_carries_no_options(self):
        ended = EndedTable(TableId("0" * 32), 7, Ending.empty(1800))

        assert view_of(ended, ANNA, NOBODY_CONNECTED).options is None
