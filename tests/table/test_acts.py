from dataclasses import replace

import pytest

from skat.engine.bidding import Bid, Hold, Pass, Play
from skat.engine.cards import DECK
from skat.engine.deal import Position
from skat.engine.declaration import Announcement, Declaration, PutBack, TakeSkat
from skat.engine.games import GameKind
from skat.engine.kontra import Word, WordSaid
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschOptions, RamschScoring
from skat.engine.schieberamsch import DeclareGrandHand, GrandHandRule, Push, PushingRule, Put, Take
from skat.engine.tricks import CardPlayed
from skat.table.acts import HAND_SPAN, LAST_SLOT, ActKind, Dealt, Played, next_seq_of
from skat.table.game_list import GameEnding
from skat.table.member_view import member_acts_of
from skat.table.records import GiveUpAsked, HandProgress, RamschOccasion, RamschSetting, Series, TableOptions
from tests.support.played_game import (
    HERZ_HAND,
    a_ramsch_entry,
    a_whole_game,
    after_a_game,
    after_the_first_game,
    an_entry,
    declared_herz_hand,
    table_in,
)

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND
# Seat 2 deals in `table_in`: seat 3 is forehand, seat 1 middlehand and seat 2 rearhand.
FOREHAND_SEAT, MIDDLEHAND_SEAT, REARHAND_SEAT, DEALER_SEAT = 3, 1, 2, 2
SEATED_ACCOUNT = "account-forehand"
MIDDLEHAND_ACCOUNT = "account-middlehand"
REARHAND_ACCOUNT = "account-rearhand"
A_STAGE_WITH_GRAND_HAND = TableOptions(
    ramsch=RamschSetting(
        RamschOccasion.PASSED_IN,
        RamschOptions(RamschScoring.POINTS, JungfrauRule.DOUBLES_LOSER, DurchmarschRule.WINS_120),
        PushingRule.JACKS_STAY,
        GrandHandRule.ALLOWED,
    )
)


def a_hand(progress=None, series=Series(36, 1), options=None):  # noqa: B008 - Series is frozen
    return replace(table_in(progress or HandProgress(), options), series=series)


def kinds(table):
    return [each.kind for each in member_acts_of(table, SEATED_ACCOUNT).acts]


class TestWhatHappenedInTheRunningHand:
    @pytest.mark.parametrize(
        ("account", "dealt"),
        [
            pytest.param(SEATED_ACCOUNT, DECK[0:10], id="forehand"),
            pytest.param(MIDDLEHAND_ACCOUNT, DECK[10:20], id="middlehand"),
            pytest.param(REARHAND_ACCOUNT, DECK[20:30], id="rearhand-the-dealer"),
        ],
    )
    def test_a_dealt_hand_holds_one_line_the_table_says_with_the_dealer_and_the_readers_own_cards(self, account, dealt):
        (deal,) = member_acts_of(a_hand(), account).acts

        assert (deal.kind, deal.seat, deal.detail) == (ActKind.DEAL, None, Dealt(DEALER_SEAT, dealt))

    def test_a_deal_names_the_same_cards_at_every_later_read_of_the_hand(self):
        (deal, *_) = member_acts_of(a_hand(), SEATED_ACCOUNT).acts
        later = a_hand(replace(declared_herz_hand(), plays=a_whole_game(a_hand(declared_herz_hand()))[:5]))

        assert member_acts_of(later, SEATED_ACCOUNT).acts[0] == deal

    def test_each_auction_step_is_a_line_of_the_seat_that_took_it_in_the_order_taken(self):
        steps = (Bid(MIDDLEHAND, 18), Hold(FOREHAND), Bid(MIDDLEHAND, 20), Pass(FOREHAND))
        table = a_hand(HandProgress(auction=steps))

        assert [(each.kind, each.seat, each.detail) for each in member_acts_of(table, SEATED_ACCOUNT).acts[1:]] == [
            (ActKind.BID, MIDDLEHAND_SEAT, 18),
            (ActKind.HOLD, FOREHAND_SEAT, 18),
            (ActKind.BID, MIDDLEHAND_SEAT, 20),
            (ActKind.PASS, FOREHAND_SEAT, None),
        ]

    def test_the_forehand_who_plays_at_the_lowest_bid_bids_it(self):
        steps = (Pass(MIDDLEHAND), Pass(REARHAND), Play(FOREHAND))
        table = a_hand(HandProgress(auction=steps))

        assert [(each.kind, each.detail) for each in member_acts_of(table, SEATED_ACCOUNT).acts[-1:]] == [
            (ActKind.BID, 18)
        ]

    def test_the_declarers_steps_follow_the_auction_and_name_the_cards_to_the_declarer_alone(self):
        declared = replace(HERZ_HAND, hand=False)
        table = a_hand(replace(declared_herz_hand(), declaring=(TakeSkat(), PutBack((DECK[10], DECK[11])), declared)))

        declaring = member_acts_of(table, SEATED_ACCOUNT).acts[4:]
        assert [(each.kind, each.seat) for each in declaring] == [
            (ActKind.TAKE_SKAT, MIDDLEHAND_SEAT),
            (ActKind.PUT_BACK, MIDDLEHAND_SEAT),
            (ActKind.DECLARE, MIDDLEHAND_SEAT),
        ]
        assert [each.detail for each in declaring[:2]] == [None, None]
        assert declaring[2].detail == Declaration(
            GameKind.HERZ, hand=False, ouvert=False, announcement=Announcement.NONE
        )
        assert [each.detail for each in member_acts_of(table, MIDDLEHAND_ACCOUNT).acts[4:6]] == [
            DECK[30:32],
            (DECK[10], DECK[11]),
        ]

    def test_a_trick_is_told_by_its_third_card_with_the_seat_that_took_it(self):
        table = a_hand(declared_herz_hand())
        trick = a_whole_game(table)[:4]
        played = member_acts_of(replace(table, progress=replace(table.progress, plays=trick)), SEATED_ACCOUNT).acts[5:]

        assert [(each.seat, each.detail) for each in played] == [
            (FOREHAND_SEAT, Played(trick[0].card, None)),
            (MIDDLEHAND_SEAT, Played(trick[1].card, None)),
            (REARHAND_SEAT, Played(trick[2].card, REARHAND_SEAT)),
            (REARHAND_SEAT, Played(trick[3].card, None)),
        ]

    def test_a_ramsch_stage_names_the_skat_taken_and_put_back_to_the_seat_that_did_it_and_hands_it_on(self):
        steps = (Pass(MIDDLEHAND), Pass(REARHAND), Pass(FOREHAND))
        pushing = (Take(FOREHAND), Put(FOREHAND, (DECK[0], DECK[1])), Take(MIDDLEHAND))
        table = a_hand(HandProgress(auction=steps, pushing=pushing), options=A_STAGE_WITH_GRAND_HAND)

        details = {
            account: [each.detail for each in member_acts_of(table, account).acts[4:]]
            for account in (SEATED_ACCOUNT, MIDDLEHAND_ACCOUNT, REARHAND_ACCOUNT)
        }

        assert details == {
            SEATED_ACCOUNT: [DECK[30:32], (DECK[0], DECK[1]), None],
            MIDDLEHAND_ACCOUNT: [None, None, (DECK[0], DECK[1])],
            REARHAND_ACCOUNT: [None, None, None],
        }

    def test_the_stage_before_a_ramsch_is_a_line_for_each_step_and_a_grand_hand_is_a_declaration(self):
        steps = (Pass(MIDDLEHAND), Pass(REARHAND), Pass(FOREHAND))
        pushing = (Take(FOREHAND), Put(FOREHAND, (DECK[0], DECK[1])), Push(MIDDLEHAND), DeclareGrandHand(REARHAND))
        table = a_hand(HandProgress(auction=steps, pushing=pushing), options=A_STAGE_WITH_GRAND_HAND)

        stage = member_acts_of(table, SEATED_ACCOUNT).acts[4:]
        assert [(each.kind, each.seat) for each in stage] == [
            (ActKind.TAKE_SKAT, FOREHAND_SEAT),
            (ActKind.PUT_BACK, FOREHAND_SEAT),
            (ActKind.PUSH, MIDDLEHAND_SEAT),
            (ActKind.DECLARE, REARHAND_SEAT),
        ]

    def test_words_stand_between_the_cards_they_were_said_after_and_before(self):
        first, second, third = a_whole_game(a_hand(declared_herz_hand()))[:3]
        progress = replace(
            declared_herz_hand(),
            plays=(first, second, third),
            words=(
                WordSaid(REARHAND, Word.KONTRA, 0),
                WordSaid(MIDDLEHAND, Word.RE, 2),
                WordSaid(REARHAND, Word.SUPRA, 3),
            ),
        )

        played = member_acts_of(a_hand(progress), SEATED_ACCOUNT).acts[5:]
        assert [(each.kind, each.detail) for each in played] == [
            (ActKind.WORD, Word.KONTRA),
            (ActKind.PLAY, Played(first.card, None)),
            (ActKind.PLAY, Played(second.card, None)),
            (ActKind.WORD, Word.RE),
            (ActKind.PLAY, Played(third.card, REARHAND_SEAT)),
            (ActKind.WORD, Word.SUPRA),
        ]

    def test_a_give_up_that_stands_unanswered_is_no_line(self):
        table = a_hand(declared_herz_hand())
        asked = replace(table, progress=replace(table.progress, give_up=GiveUpAsked(MIDDLEHAND, REARHAND)))

        assert member_acts_of(asked, SEATED_ACCOUNT).acts == member_acts_of(table, SEATED_ACCOUNT).acts


class TestNumbering:
    def test_the_lines_of_a_hand_are_numbered_one_after_the_other_in_order(self):
        seqs = [each.seq for each in member_acts_of(a_hand(declared_herz_hand(), Series(36, 5)), SEATED_ACCOUNT).acts]

        assert len(seqs) > 1
        assert seqs == list(range(seqs[0], seqs[0] + len(seqs)))

    @pytest.mark.parametrize(
        ("earlier", "later"),
        [
            pytest.param(Series(36, 4), Series(36, 5), id="the-next-deal"),
            pytest.param(Series(99, 99), Series(99, 1, number=2), id="the-next-series"),
        ],
    )
    def test_a_later_hand_numbers_all_its_lines_above_every_line_of_an_earlier_one(self, earlier, later):
        before = member_acts_of(
            a_hand(replace(declared_herz_hand(), plays=(CardPlayed(FOREHAND, DECK[0]),)), earlier), SEATED_ACCOUNT
        ).acts
        after = member_acts_of(a_hand(HandProgress(), later), SEATED_ACCOUNT).acts

        assert min(each.seq for each in after) > max(each.seq for each in before)

    def test_a_table_that_keeps_no_series_numbers_no_hand_and_holds_no_line(self):
        table = a_hand(series=None)

        assert (member_acts_of(table, SEATED_ACCOUNT).acts, next_seq_of(table)) == ((), 1)

    def test_before_the_first_deal_the_next_line_is_the_first_of_the_first_hand(self):
        table = replace(a_hand(series=Series(36, 0)), hand=None, dealer=None)

        (first_deal, *_) = member_acts_of(a_hand(series=Series(36, 1)), SEATED_ACCOUNT).acts
        assert (member_acts_of(table, SEATED_ACCOUNT).acts, next_seq_of(table)) == ((), first_deal.seq)


class TestHandsThatEnd:
    def test_a_result_is_the_last_line_of_its_hand_whatever_the_hand_had_before_it(self):
        running = a_hand(declared_herz_hand(), Series(36, 3))
        ended = replace(after_the_first_game(running), series=Series(36, 3))

        (result,) = member_acts_of(ended, SEATED_ACCOUNT).acts
        assert (result.kind, result.seat, result.seq % HAND_SPAN) == (ActKind.RESULT, None, LAST_SLOT)
        assert max(each.seq for each in member_acts_of(running, SEATED_ACCOUNT).acts) < result.seq

    @pytest.mark.parametrize(
        ("ending", "kind"),
        [
            pytest.param(GameEnding.GIVEN_UP, ActKind.GIVE_UP, id="given-up"),
            pytest.param(GameEnding.SHORTENED, ActKind.SHORTEN, id="shortened"),
            pytest.param(GameEnding.PLAYED_OPEN, ActKind.PLAY_OPEN, id="played-open"),
            pytest.param(GameEnding.THROWN_DOWN, ActKind.THROW_DOWN, id="thrown-down"),
        ],
    )
    def test_a_game_ended_early_says_who_ended_it_before_its_result(self, ending, kind):
        entry = replace(an_entry(), ending=ending, ended_by_seat=2)
        ended = replace(after_a_game(a_hand(), entry), series=Series(36, 3))

        assert [(each.kind, each.seat) for each in member_acts_of(ended, SEATED_ACCOUNT).acts] == [
            (kind, 2),
            (ActKind.RESULT, None),
        ]

    def test_a_ramsch_result_is_a_line_too(self):
        ended = replace(after_a_game(a_hand(), a_ramsch_entry()), series=Series(36, 3))

        assert kinds(ended) == [ActKind.RESULT]

    def test_a_hand_passed_in_keeps_its_steps_and_ends_in_a_line(self):
        steps = (Pass(MIDDLEHAND), Pass(REARHAND), Pass(FOREHAND))
        passed_in = replace(a_hand(HandProgress(auction=steps)), hand=None)

        assert kinds(passed_in) == [ActKind.DEAL, ActKind.PASS, ActKind.PASS, ActKind.PASS, ActKind.PASSED_IN]
        assert member_acts_of(passed_in, SEATED_ACCOUNT).acts[-1].seq % HAND_SPAN == LAST_SLOT

    def test_a_table_whose_hand_ended_with_no_result_holds_no_line(self):
        assert member_acts_of(replace(a_hand(), hand=None), SEATED_ACCOUNT).acts == ()

    def test_a_hand_aborted_by_a_vote_leaves_one_line(self):
        aborted = replace(a_hand(HandProgress(aborted=True)), hand=None)

        (line,) = member_acts_of(aborted, SEATED_ACCOUNT).acts
        assert (line.kind, line.seat, line.seq % HAND_SPAN) == (ActKind.ABORTED, None, LAST_SLOT)
