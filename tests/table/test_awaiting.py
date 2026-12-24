"""Whether the table waits for a seat is decided from the seat's own view, in eight cases."""

from dataclasses import replace

import pytest

from skat.engine.bidding import Bid, Pass
from skat.engine.cards import DECK
from skat.engine.deal import Position
from skat.engine.declaration import Announcement, Declare, PutBack, TakeSkat
from skat.engine.games import GameKind
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer, Word, WordSaid
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschOptions, RamschScoring
from skat.table.awaiting import WaitingCase, answerer_seats, awaited_seats, awaits_you, waiting_case
from skat.table.kontra import KontraCommand, decide_kontra
from skat.table.records import (
    Actor,
    Chair,
    EndedTable,
    Ending,
    HandProgress,
    NoWordSaid,
    RamschOccasion,
    RamschSetting,
    Series,
    TableId,
    TableOptions,
)
from skat.table.rules import decide_sit
from skat.table.views import view_of
from tests.support.open_chairs import PHASES, REARHAND_SEAT, newcomer, sent_away
from tests.support.played_game import (
    SAT_AT,
    a_whole_game,
    an_end_proposal,
    asked_by_an_opponent,
    asked_by_the_declarer,
    asked_to_shorten,
    between_games,
    declared_herz_hand,
    table_in,
)

MIDDLEHAND, REARHAND, FOREHAND = "account-middlehand", "account-rearhand", "account-forehand"
EVERYONE = (MIDDLEHAND, REARHAND, FOREHAND)
# Seat 2 deals, so the seats 1, 2 and 3 are middlehand, rearhand and forehand.
SEAT_OF = {MIDDLEHAND: 1, REARHAND: 2, FOREHAND: 3}
RAMSCH = TableOptions(
    ramsch=RamschSetting(
        RamschOccasion.PASSED_IN,
        RamschOptions(RamschScoring.SKAT_TO_LOSER, JungfrauRule.OFF, DurchmarschRule.WINS_120_FLAT),
    )
)
KONTRA_OPTIONS = TableOptions(
    kontra=KontraOptions(KontraSayer.ANY_OPPONENT, KontraReach.KONTRA_RE, KontraDeadline.OWN_CARD)
)
FIRST_CARD_OPTIONS = TableOptions(
    kontra=KontraOptions(KontraSayer.ANY_OPPONENT, KontraReach.KONTRA_RE, KontraDeadline.FIRST_CARD)
)
BIDDERS_ONLY_OPTIONS = TableOptions(
    kontra=KontraOptions(KontraSayer.BIDDERS_ONLY, KontraReach.KONTRA_RE, KontraDeadline.OWN_CARD)
)
ALL_PASS = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
HERZ_HAND = Declare(GameKind.HERZ, hand=True, ouvert=False, announcement=Announcement.NONE)
FOREHAND_DECLINED = ((Position.FOREHAND, Word.KONTRA),)
BOTH_DECLINED = ((Position.FOREHAND, Word.KONTRA), (Position.REARHAND, Word.KONTRA))
DECLARER_BID = (Bid(Position.MIDDLEHAND, 18), Pass(Position.FOREHAND), Pass(Position.REARHAND))


def waiting_for(table):
    """The accounts of the seated whose own view says the table waits for them."""
    return {account for account in EVERYONE if awaits_you(view_of(table, account, frozenset()))}


class TestTheTurnOfTheHand:
    @pytest.mark.parametrize(
        ("progress", "options", "waiting"),
        [
            pytest.param(HandProgress(), None, {MIDDLEHAND}, id="auction-first-bid"),
            pytest.param(HandProgress((Bid(Position.MIDDLEHAND, 18),)), None, {FOREHAND}, id="auction-answer"),
            pytest.param(HandProgress(DECLARER_BID), None, {MIDDLEHAND}, id="declarer-takes-the-skat"),
            pytest.param(
                HandProgress(DECLARER_BID, declaring=(TakeSkat(),)), None, {MIDDLEHAND}, id="declarer-puts-back"
            ),
            pytest.param(declared_herz_hand(), None, {FOREHAND}, id="play-forehand-leads"),
            pytest.param(HandProgress(ALL_PASS), RAMSCH, {FOREHAND}, id="ramsch-play"),
        ],
    )
    def test_the_seat_on_turn_is_awaited_and_no_other(self, progress, options, waiting):
        table = table_in(progress, options)

        assert waiting_for(table) == waiting

    def test_the_declarer_is_still_awaited_after_the_skat_went_back_until_the_game_is_declared(self):
        table = table_in(HandProgress(DECLARER_BID, declaring=(TakeSkat(), PutBack(DECK[30:32]))))

        assert MIDDLEHAND in waiting_for(table)


def kontra_hand(words=(), no_words=(), plays=0, options=KONTRA_OPTIONS):
    """The declared Herz Hand game at a table with Kontra, the words said and the answers of no word given."""
    table = table_in(declared_herz_hand(), options)
    progress = replace(
        table.progress,
        plays=a_whole_game(table)[:plays],
        words=tuple(words),
        no_words=frozenset(NoWordSaid(position, word) for position, word in no_words),
    )
    return replace(table, progress=progress)


def case_for(table, account):
    return waiting_case(view_of(table, account, frozenset()))


class TestTheWaitingCase:
    @pytest.mark.parametrize(
        ("table", "account", "case"),
        [
            pytest.param(table_in(HandProgress()), MIDDLEHAND, WaitingCase.TURN, id="the-seat-on-turn"),
            pytest.param(asked_by_the_declarer(None), REARHAND, WaitingCase.GIVE_UP, id="an-unanswered-give-up"),
            pytest.param(asked_by_the_declarer(None), FOREHAND, WaitingCase.TURN, id="the-turn-before-the-give-up"),
            pytest.param(
                asked_by_an_opponent(), REARHAND, WaitingCase.GIVE_UP, id="the-partner-on-an-opponents-give-up"
            ),
            pytest.param(
                asked_by_an_opponent(), MIDDLEHAND, None, id="nothing-for-the-seat-on-turn-while-the-partner-is-asked"
            ),
            pytest.param(
                asked_by_an_opponent(open_play=True),
                MIDDLEHAND,
                WaitingCase.GIVE_UP,
                id="the-declarer-on-an-opponents-wrong-open-play",
            ),
            pytest.param(
                asked_by_an_opponent(open_play=True), FOREHAND, None, id="nothing-for-the-opponent-who-played-open"
            ),
            pytest.param(kontra_hand(), REARHAND, WaitingCase.KONTRA, id="an-unanswered-kontra-word"),
            pytest.param(kontra_hand(), FOREHAND, WaitingCase.TURN, id="the-turn-before-the-kontra-word"),
            pytest.param(
                between_games(SEAT_OF[REARHAND]), MIDDLEHAND, WaitingCase.RESULT, id="a-result-not-yet-continued"
            ),
            pytest.param(
                between_games(proposal=an_end_proposal(1)),
                REARHAND,
                WaitingCase.END_PROPOSAL,
                id="an-early-end-proposal-before-the-result-it-stands-beside",
            ),
            pytest.param(
                between_games(SEAT_OF[MIDDLEHAND], series=Series(12, 12)),
                REARHAND,
                WaitingCase.SERIES_END,
                id="a-series-end-before-the-result-it-stands-beside",
            ),
            pytest.param(between_games(1, 2, 3), REARHAND, None, id="nothing-once-all-continued"),
            pytest.param(
                sent_away(kontra_hand(), REARHAND_SEAT), REARHAND, None, id="nothing-while-a-chair-of-the-hand-is-open"
            ),
        ],
    )
    def test_the_first_case_that_holds_for_the_seat_is_named(self, table, account, case):
        assert case_for(table, account) is case

    def test_an_account_without_a_chair_waits_for_no_case(self):
        view = view_of(between_games(), "account-watcher", frozenset({"account-watcher"}))

        assert waiting_case(view) is None


class TestAKontraWord:
    def test_the_seat_is_not_awaited_for_a_word_while_a_chair_of_the_hand_is_open(self):
        assert waiting_for(sent_away(kontra_hand(), REARHAND_SEAT)) == set()

    def test_the_answer_raises_the_revision_and_ends_the_wait(self):
        table = kontra_hand()
        before = view_of(table, REARHAND, frozenset())

        after = view_of(
            decide_kontra(
                table, Actor(REARHAND, "Rhea"), KontraCommand("c", table.id.value, table.version, None)
            ).table,
            REARHAND,
            frozenset(),
        )

        assert (awaits_you(before), awaits_you(after)) == (True, False)
        assert after.version > before.version


class TestTheFirstCardWaitingForOtherSeatsWords:
    """At a table whose words end with the first card, the leader is not awaited while only other seats owe a word."""

    @pytest.mark.parametrize(
        ("no_words", "account", "case"),
        [
            pytest.param((), FOREHAND, WaitingCase.TURN, id="the-leader-who-owes-a-word-itself-is-on-turn"),
            pytest.param(FOREHAND_DECLINED, FOREHAND, None, id="nothing-for-the-leader-while-another-seat-owes-a-word"),
            pytest.param(FOREHAND_DECLINED, REARHAND, WaitingCase.KONTRA, id="the-seat-that-owes-the-word-keeps-it"),
            pytest.param(FOREHAND_DECLINED, MIDDLEHAND, None, id="nothing-for-the-declarer"),
            pytest.param(
                BOTH_DECLINED, FOREHAND, WaitingCase.TURN, id="the-leader-is-on-turn-once-the-last-word-is-in"
            ),
        ],
    )
    def test_the_leader_is_awaited_only_while_no_other_seat_owes_the_first_card_a_word(self, no_words, account, case):
        assert case_for(kontra_hand(no_words=no_words, options=FIRST_CARD_OPTIONS), account) is case


class TestAGiveUpQuestion:
    @pytest.mark.parametrize(
        ("declined_by", "waiting"),
        [
            pytest.param(None, {FOREHAND, REARHAND}, id="an-opponent-who-has-not-answered-though-not-on-turn"),
            pytest.param(Position.REARHAND, {FOREHAND}, id="not-the-opponent-who-declined-nor-the-asker"),
        ],
    )
    def test_the_opponents_who_have_not_answered_are_awaited(self, declined_by, waiting):
        assert waiting_for(asked_by_the_declarer(declined_by)) == waiting


class TestAShorteningQuestion:
    @pytest.mark.parametrize(
        ("agreed_by", "waiting"),
        [
            pytest.param(None, {FOREHAND, REARHAND}, id="both-opponents-who-have-not-answered"),
            pytest.param(Position.REARHAND, {FOREHAND}, id="not-the-opponent-who-agreed-nor-the-asker"),
        ],
    )
    def test_the_opponents_who_have_not_agreed_are_awaited(self, agreed_by, waiting):
        assert waiting_for(asked_to_shorten(agreed_by)) == waiting


class TestWhoAnswersARequest:
    @pytest.mark.parametrize(
        ("asking_seat", "declarer_seat", "declarer_answers", "answering"),
        [
            pytest.param(2, 2, False, (1, 3), id="both-opponents-answer-the-declarers-request"),
            pytest.param(1, 2, False, (3,), id="the-partner-answers-an-opponents-give-up"),
            pytest.param(3, 2, True, (2,), id="the-declarer-answers-a-wrong-open-play-or-an-offer"),
        ],
    )
    def test_the_seats_that_answer_a_request(self, asking_seat, declarer_seat, declarer_answers, answering):
        assert (
            answerer_seats(asking_seat=asking_seat, declarer_seat=declarer_seat, declarer_answers=declarer_answers)
            == answering
        )


class TestAnOpponentsGiveUp:
    @pytest.mark.parametrize(
        ("opponent", "partner"),
        [(Position.FOREHAND, REARHAND), (Position.REARHAND, FOREHAND)],
        ids=["forehand-asks", "rearhand-asks"],
    )
    def test_his_partner_alone_is_awaited_not_the_seat_on_turn_nor_the_asker_nor_the_declarer(self, opponent, partner):
        assert waiting_for(asked_by_an_opponent(opponent)) == {partner}

    def test_the_declarer_alone_is_awaited_on_an_opponents_wrong_open_play(self):
        assert waiting_for(asked_by_an_opponent(open_play=True)) == {MIDDLEHAND}

    def test_the_kontra_word_the_asker_has_open_is_not_awaited(self):
        assert waiting_for(kontra_hand()) == {FOREHAND, REARHAND}

        assert waiting_for(asked_by_an_opponent(options=KONTRA_OPTIONS)) == {REARHAND}

    def test_the_seat_on_turn_is_awaited_again_once_the_give_up_is_gone(self):
        asked = asked_by_an_opponent()
        playing_on = replace(asked, progress=replace(asked.progress, give_up=None))

        assert waiting_for(playing_on) == {FOREHAND}


class TestAnEarlyEndProposal:
    @pytest.mark.parametrize(
        ("proposal", "waiting"),
        [
            pytest.param(an_end_proposal(1), {REARHAND, FOREHAND}, id="the-seats-that-have-not-answered"),
            pytest.param(an_end_proposal(1, 2), {FOREHAND}, id="not-the-proposer-nor-the-accepter"),
        ],
    )
    def test_the_seats_that_have_not_answered_are_awaited(self, proposal, waiting):
        assert waiting_for(between_games(proposal=proposal)) == waiting

    def test_the_proposer_waits_for_nothing_until_the_proposal_is_gone(self):
        proposed = between_games(proposal=an_end_proposal(1))
        gone = replace(proposed, series=replace(proposed.series, end_proposal=None))

        assert (case_for(proposed, MIDDLEHAND), case_for(gone, MIDDLEHAND)) == (None, WaitingCase.RESULT)


def with_a_free_first_chair(table):
    return replace(table, chairs=(Chair(1, None), *table.chairs[1:]))


def with_a_free_third_chair(table):
    return replace(table, hand=None, chairs=(table.chairs[0], table.chairs[1], Chair(3, None)))


@pytest.mark.parametrize(
    ("table", "waiting"),
    [
        pytest.param(kontra_hand(), {FOREHAND, REARHAND}, id="both-opponents-for-kontra-and-forehand-for-the-lead"),
        pytest.param(
            kontra_hand(no_words=[(Position.REARHAND, Word.KONTRA)]),
            {FOREHAND},
            id="not-the-opponent-who-answered",
        ),
        pytest.param(
            kontra_hand(no_words=[(Position.FOREHAND, Word.KONTRA), (Position.REARHAND, Word.KONTRA)]),
            {FOREHAND},
            id="only-the-turn-once-both-answered",
        ),
        pytest.param(
            kontra_hand(words=[WordSaid(Position.FOREHAND, Word.KONTRA, 0)]),
            {MIDDLEHAND, FOREHAND},
            id="the-declarer-for-re-and-no-other-opponent-for-kontra",
        ),
        pytest.param(
            kontra_hand(
                words=[WordSaid(Position.FOREHAND, Word.KONTRA, 0)],
                no_words=[(Position.FOREHAND, Word.KONTRA), (Position.MIDDLEHAND, Word.RE)],
            ),
            {FOREHAND},
            id="the-answer-of-an-earlier-word-and-the-declarers-answer-end-the-wait",
        ),
        pytest.param(
            kontra_hand(plays=1),
            {MIDDLEHAND, REARHAND},
            id="an-opponent-who-played-his-card-is-no-longer-awaited-for-the-word",
        ),
        pytest.param(
            kontra_hand(options=BIDDERS_ONLY_OPTIONS),
            {FOREHAND},
            id="an-opponent-who-did-not-bid-at-a-bidders-only-table-is-not-awaited",
        ),
        pytest.param(
            kontra_hand(words=[WordSaid(Position.FOREHAND, Word.KONTRA, 0), WordSaid(Position.MIDDLEHAND, Word.RE, 0)]),
            {FOREHAND},
            id="no-word-is-left-within-the-reach",
        ),
        pytest.param(
            between_games(SEAT_OF[REARHAND]), {MIDDLEHAND, FOREHAND}, id="a-result-awaits-who-has-not-continued"
        ),
        pytest.param(between_games(1, 2, 3), set(), id="a-result-awaits-nobody-once-all-continued"),
        pytest.param(
            between_games(SEAT_OF[MIDDLEHAND], series=Series(12, 12)),
            {REARHAND, FOREHAND},
            id="a-series-over-awaits-who-has-not-marked-new-series",
        ),
        pytest.param(
            between_games(series=Series(12, 1, ended_early=True)),
            set(EVERYONE),
            id="a-series-ended-early-awaits-the-unmarked-like-one-that-ran-out",
        ),
        pytest.param(
            between_games(1, 2, 3, series=Series(12, 12)), set(), id="a-series-over-awaits-nobody-once-all-marked"
        ),
        pytest.param(with_a_free_first_chair(between_games()), {REARHAND, FOREHAND}, id="a-free-chair-is-not-awaited"),
        pytest.param(
            replace(table_in(HandProgress(ALL_PASS)), hand=None), set(), id="a-passed-in-hand-while-it-pauses"
        ),
        pytest.param(
            with_a_free_third_chair(table_in(HandProgress())), set(), id="fewer-than-three-chairs-and-no-result"
        ),
    ],
)
def test_the_seats_that_a_kontra_word_a_result_or_nothing_waits_for_are_the_awaited_seats(table, waiting):
    assert waiting_for(table) == waiting


class TestNothingIsAwaited:
    def test_an_account_without_a_chair_is_not_awaited(self):
        view = view_of(between_games(), "account-watcher", frozenset({"account-watcher"}))

        assert awaits_you(view) is False

    def test_an_ended_table_awaits_nobody(self):
        ended = EndedTable(TableId("0" * 32), 9, Ending.empty(3600))

        assert awaits_you(view_of(ended, MIDDLEHAND, frozenset())) is False


class TestTheAwaitedSeats:
    """The seats the table waits for are the same for every viewer, a watcher included, and hold no Kontra word."""

    @pytest.mark.parametrize(
        ("table", "seats"),
        [
            pytest.param(table_in(HandProgress()), {1}, id="the-turn"),
            pytest.param(
                asked_by_the_declarer(Position.REARHAND), {3}, id="a-declarers-give-up-the-opponent-unanswered"
            ),
            pytest.param(asked_by_the_declarer(None), {2, 3}, id="a-declarers-give-up-both-opponents"),
            pytest.param(asked_by_an_opponent(), {2}, id="an-opponents-give-up-his-partner-alone"),
            pytest.param(
                asked_by_an_opponent(open_play=True), {1}, id="an-opponents-wrong-open-play-the-declarer-alone"
            ),
            pytest.param(between_games(SEAT_OF[REARHAND]), {1, 3}, id="a-result-the-seats-not-ready"),
            pytest.param(
                between_games(series=Series(12, 12)), set(SEAT_OF.values()), id="a-series-end-the-seats-not-ready"
            ),
            pytest.param(
                between_games(1, 2, 3, proposal=an_end_proposal(1, 2)), {3}, id="an-end-proposal-the-unanswered"
            ),
            pytest.param(kontra_hand(plays=1), {1}, id="an-open-kontra-word-is-no-seat-but-the-turn-is"),
            pytest.param(
                kontra_hand(no_words=FOREHAND_DECLINED, options=FIRST_CARD_OPTIONS),
                set(),
                id="no-leader-while-the-first-card-waits-for-other-seats-words",
            ),
            pytest.param(
                kontra_hand(no_words=BOTH_DECLINED, options=FIRST_CARD_OPTIONS),
                {3},
                id="the-leader-once-the-last-word-is-in",
            ),
            pytest.param(sent_away(kontra_hand(), REARHAND_SEAT), set(), id="none-while-a-chair-of-the-hand-is-open"),
            pytest.param(with_a_free_first_chair(between_games()), {2, 3}, id="no-seat-without-a-sitter"),
        ],
    )
    def test_the_seats_are_the_same_for_each_viewer(self, table, seats):
        viewers = (*EVERYONE, "account-watcher")

        assert [awaited_seats(view_of(table, each, frozenset())) for each in viewers] == [seats] * len(viewers)

    def test_a_seat_with_only_a_kontra_word_open_awaits_you_but_is_no_awaited_seat(self):
        view = view_of(kontra_hand(), REARHAND, frozenset())

        assert (awaits_you(view), SEAT_OF[REARHAND] in awaited_seats(view)) == (True, False)

    def test_an_ended_table_has_none(self):
        ended = EndedTable(TableId("0" * 32), 9, Ending.empty(3600))

        assert awaited_seats(view_of(ended, MIDDLEHAND, frozenset())) == frozenset()


class TestAnOpenChair:
    """The hand waits for a sitter, so no seat is awaited and the revision rises when one joins."""

    @pytest.mark.parametrize("phase", PHASES)
    def test_no_seat_is_awaited_while_a_chair_of_the_running_hand_is_open(self, phase):
        running = PHASES[phase]()
        waiting = sent_away(running, REARHAND_SEAT)

        assert waiting_for(running)
        assert waiting_for(waiting) == set()

    @pytest.mark.parametrize(
        ("phase", "on_turn"),
        [("pushing-start", FOREHAND), ("pushing-after-the-take", FOREHAND), ("pushing-after-the-push", MIDDLEHAND)],
    )
    def test_the_seat_pushing_is_awaited_but_not_while_a_chair_is_open(self, phase, on_turn):
        running = PHASES[phase]()

        assert waiting_for(running) == {on_turn}
        assert waiting_for(sent_away(running, REARHAND_SEAT)) == set()
        assert waiting_for(sent_away(running, SEAT_OF[on_turn])) == set()

    def test_no_seat_is_awaited_for_a_give_up_question_either(self):
        for asked in (asked_by_the_declarer(), asked_by_an_opponent()):
            assert waiting_for(sent_away(asked, REARHAND_SEAT)) == set()
            assert waiting_for(sent_away(asked, SEAT_OF[MIDDLEHAND])) == set()

    def test_the_seat_on_turn_is_awaited_again_under_a_higher_revision_once_a_sitter_joins(self):
        running = PHASES["auction"]()
        waiting = sent_away(running, SEAT_OF[REARHAND])
        sitter = newcomer()

        taken = decide_sit(waiting, sitter, SEAT_OF[REARHAND], None, SAT_AT).table

        assert waiting_for(taken) == waiting_for(running)
        assert taken.version > waiting.version
