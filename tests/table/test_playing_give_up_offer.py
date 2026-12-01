"""The table's decisions at a table whose special rule makes a refused give-up cost Schneider: an opponent's give-up is
an offer the declarer accepts or refuses, and a refusal raises the level the game is won at.
"""

import random
from dataclasses import replace

import pytest

from skat.engine.bidding import Bid, Pass
from skat.engine.cards import DECK
from skat.engine.deal import Deal, Position
from skat.engine.declaration import Announcement, Declare, PutBack, TakeSkat
from skat.engine.games import GameKind
from skat.engine.tricks import PlayRefusal
from skat.engine.value import Level
from skat.table.awaiting import awaited_seats
from skat.table.game_list import GameEnding
from skat.table.hand_state import playing_of
from skat.table.playing import (
    AgreeToGiveUpCommand,
    DeclineGiveUpCommand,
    GiveUpCommand,
    PlayCardCommand,
    PlayOpenCommand,
    ShortenCommand,
    ThrowDownCommand,
    decide_agree_to_give_up,
    decide_card,
    decide_decline_give_up,
    decide_give_up,
    decide_play_open,
    decide_shorten,
    decide_throw_down,
)
from skat.table.records import GiveUpAsked, GiveUpOptions, HandProgress, Refusal, ShorteningAsked, TableOptions
from skat.table.views import view_of
from tests.support.played_game import OFFERS, a_whole_game, asked_by_an_opponent, table_in
from tests.support.seated_tables import actor_of

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND
DECLARER = MIDDLEHAND
# The dealer sits in seat 2, so the middlehand sits in seat 1 and the forehand in seat 3.
DECLARER_SEAT = 1
PARTNER_MUST_AGREE = TableOptions(give_up=GiveUpOptions(partner_agrees=True, refusing_costs_schneider=True))
WON_AT_18 = (Bid(MIDDLEHAND, 18), Pass(FOREHAND), Pass(REARHAND))
NOBODY = frozenset[str]()

# Cards played before the declarer's side stands as the case says: no trick taken, the opponents at 34 points so that
# Schneider is out of reach, and at 69 so that the game is lost.
BEFORE_ANY_TRICK, SCHNEIDER_OUT_OF_REACH, LOST = 0, 12, 21
AFTER_THE_OPPONENTS_FIRST_TRICK = 3
# After nine tricks the declarer can take no trick of the tenth.
AFTER_NINE_TRICKS = 27


def in_play(
    kind=GameKind.HERZ,
    *,
    hand=True,
    announcement=Announcement.NONE,
    demanded=Announcement.NONE,
    cards=BEFORE_ANY_TRICK,
    options=OFFERS,
    deal=None,
    **standing,
):
    """The middlehand's declared game after `cards` cards, `demanded` having been raised by refusals before."""
    declare = Declare(kind, hand=hand, ouvert=False, announcement=announcement)
    steps = (declare,) if hand else (TakeSkat(), PutBack((DECK[10], DECK[11])), declare)
    progress = HandProgress(auction=WON_AT_18, declaring=steps, give_up_demanded=demanded, **standing)
    table = table_in(progress, options)
    if deal is not None:
        table = replace(table, hand=deal)
    return replace(table, progress=replace(progress, plays=a_whole_game(table)[:cards]))


def command(kind, table, **fields):
    return kind("c", table.id.value, table.version, **fields)


def gives_up(table, position=FOREHAND):
    return decide_give_up(table, actor_of(position), command(GiveUpCommand, table))


def agrees(table, position=MIDDLEHAND):
    return decide_agree_to_give_up(table, actor_of(position), command(AgreeToGiveUpCommand, table))


def declines(table, position=MIDDLEHAND):
    return decide_decline_give_up(table, actor_of(position), command(DeclineGiveUpCommand, table))


def offered(table, position=FOREHAND):
    decision = gives_up(table, position)
    assert decision.table.progress.give_up == GiveUpAsked(position, offer=True)
    return decision.table


def refused(table):
    return declines(offered(table)).table


def valued(entry):
    """What an entry's valuation says, which two games valued alike share whatever they were declared and ended by."""
    return (
        entry.won,
        entry.game_value,
        entry.settled_value,
        entry.score,
        entry.schneider,
        entry.schwarz,
        entry.levels,
        entry.declarer_points,
    )


def the_only_entry(table):
    assert table.hand is None
    (entry,) = table.game_list
    return entry


def a_game_the_declarer_wins_after_eight_tricks(**fields):
    """The middlehand's Grand Hand on a shuffled deal where, the first legal card played each time, he stands at 61
    points after eight tricks and ends below 90.
    """
    cards = list(DECK)
    random.Random(48).shuffle(cards)  # noqa: S311 - a seeded shuffle builds one fixed deal
    deal = Deal(
        forehand=tuple(cards[0:10]),
        middlehand=tuple(cards[10:20]),
        rearhand=tuple(cards[20:30]),
        skat=tuple(cards[30:32]),
    )
    return in_play(GameKind.GRAND, cards=24, deal=deal, **fields)


class TestAnOpponentsGiveUpBecomesAnOffer:
    @pytest.mark.parametrize("opponent", [FOREHAND, REARHAND], ids=["forehand", "rearhand"])
    @pytest.mark.parametrize(
        "table",
        [
            in_play(GameKind.HERZ, hand=True),
            in_play(GameKind.HERZ, hand=False),
            in_play(GameKind.GRAND, hand=True),
            in_play(GameKind.GRAND, hand=False),
            in_play(GameKind.HERZ, hand=True, announcement=Announcement.SCHNEIDER),
            in_play(GameKind.HERZ, cards=AFTER_THE_OPPONENTS_FIRST_TRICK),
        ],
        ids=["suit hand", "suit", "grand hand", "grand", "announced schneider", "after a trick"],
    )
    def test_the_declarer_is_asked_and_the_game_goes_on(self, table, opponent):
        decision = gives_up(table, opponent)

        assert decision.refusal is None
        assert decision.table.progress.give_up == GiveUpAsked(opponent, offer=True)
        assert (decision.table.hand, decision.table.game_list) == (table.hand, ())
        assert decision.table.version == table.version + 1

    def test_only_the_declarer_is_awaited_and_the_view_says_the_request_is_an_offer_and_what_a_refusal_demands(self):
        table = offered(in_play())

        view = view_of(table, "account-middlehand", NOBODY)

        assert awaited_seats(view) == {DECLARER_SEAT}
        assert view.hand.playing.give_up.refusal_demands is Announcement.SCHNEIDER

    @pytest.mark.parametrize("answer", [agrees, declines], ids=["yes", "no"])
    @pytest.mark.parametrize("answerer", [FOREHAND, REARHAND], ids=["asker", "partner"])
    def test_no_opponent_answers_it(self, answer, answerer):
        table = offered(in_play())

        decision = answer(table, answerer)

        assert (decision.refusal, decision.table) == (Refusal.NOT_DECLARER, table)

    def test_another_give_up_while_it_stands_changes_nothing(self):
        table = offered(in_play())

        assert gives_up(table, REARHAND).table == table


class TestNoOffer:
    @pytest.mark.parametrize(
        "table",
        [
            in_play(options=TableOptions()),
            in_play(GameKind.NULL),
            in_play(announcement=Announcement.SCHWARZ),
            in_play(demanded=Announcement.SCHWARZ),
            in_play(cards=LOST),
            in_play(cards=SCHNEIDER_OUT_OF_REACH),
            in_play(demanded=Announcement.SCHNEIDER, cards=AFTER_THE_OPPONENTS_FIRST_TRICK),
        ],
        ids=[
            "variant off",
            "null",
            "schwarz announced",
            "schwarz demanded",
            "already lost",
            "schneider out of reach",
            "schwarz out of reach after a refusal",
        ],
    )
    def test_the_give_up_ends_the_game_as_it_does_without_the_variant(self, table):
        today = gives_up(replace(table, options=TableOptions()))

        decision = gives_up(table)

        entry = the_only_entry(decision.table)
        assert (entry.ending, entry.ended_by_seat) == (GameEnding.GIVEN_UP, 3)
        assert decision.table.game_list == today.table.game_list

    @pytest.mark.parametrize(
        "table",
        [in_play(GameKind.NULL), in_play(announcement=Announcement.SCHWARZ), in_play(cards=LOST)],
        ids=["null", "schwarz announced", "already lost"],
    )
    def test_the_partners_yes_ends_the_game_as_it_does_without_the_variant(self, table):
        table = replace(table, options=PARTNER_MUST_AGREE)
        asked = gives_up(table).table
        assert asked.progress.give_up == GiveUpAsked(FOREHAND)

        decision = agrees(asked, REARHAND)

        today = agrees(
            gives_up(replace(table, options=TableOptions(give_up=GiveUpOptions(partner_agrees=True)))).table, REARHAND
        )
        assert the_only_entry(decision.table) == the_only_entry(today.table)


class TestAcceptingBeforeAnyRefusal:
    @pytest.mark.parametrize(
        "table",
        [in_play(), in_play(hand=False), a_game_the_declarer_wins_after_eight_tricks()],
        ids=["suit hand", "suit", "a game already won"],
    )
    def test_it_ends_the_game_as_the_give_up_does_without_the_variant(self, table):
        today = gives_up(replace(table, options=TableOptions()))

        decision = agrees(offered(table))

        assert decision.table.game_list == today.table.game_list
        assert the_only_entry(decision.table).demanded is Announcement.NONE

    def test_a_game_already_won_ends_as_won(self):
        entry = the_only_entry(agrees(offered(a_game_the_declarer_wins_after_eight_tricks())).table)

        assert entry.won


class TestARefusal:
    @pytest.mark.parametrize(
        ("announced", "demanded"),
        [(Announcement.NONE, Announcement.SCHNEIDER), (Announcement.SCHNEIDER, Announcement.SCHWARZ)],
        ids=["none to schneider", "schneider to schwarz"],
    )
    def test_it_raises_the_demanded_level_one_step_from_the_announcement_and_the_game_goes_on(
        self, announced, demanded
    ):
        table = offered(in_play(announcement=announced))

        decision = declines(table)

        assert decision.refusal is None
        assert (decision.table.progress.give_up, decision.table.progress.give_up_demanded) == (None, demanded)
        assert (decision.table.hand, decision.table.game_list) == (table.hand, ())
        assert decision.table.version == table.version + 1
        assert playing_of(decision.table).announcement is demanded

    def test_a_second_refusal_raises_it_one_step_from_the_last_demand(self):
        table = refused(in_play())

        assert refused(table).progress.give_up_demanded is Announcement.SCHWARZ

    def test_it_shows_no_cards(self):
        table = refused(in_play())

        for viewer in ("account-forehand", "account-rearhand"):
            assert view_of(table, viewer, NOBODY).hand.playing.open_hands == ()
        assert (table.progress.shortening_refused_by, table.progress.played_open) == (None, frozenset())

    def test_the_demand_stays_through_the_cards(self):
        table = refused(in_play())
        card = a_whole_game(table)[0]

        played = decide_card(table, actor_of(card.position), command(PlayCardCommand, table, card=card.card))

        assert played.table.progress.give_up_demanded is Announcement.SCHNEIDER

    def test_a_wrong_open_plays_play_on_is_no_refusal(self):
        table = asked_by_an_opponent(FOREHAND, OFFERS, open_play=True)

        decision = declines(table)

        assert decision.table.progress.give_up_demanded is Announcement.NONE
        assert decision.table.progress.played_open == {FOREHAND}


class TestThePartnersYesComesFirst:
    def test_it_becomes_the_offer_the_declarer_answers(self):
        asked = gives_up(in_play(options=PARTNER_MUST_AGREE)).table

        assert asked.progress.give_up == GiveUpAsked(FOREHAND)
        assert view_of(asked, "account-middlehand", NOBODY).hand.playing.give_up.refusal_demands is None
        assert agrees(asked, MIDDLEHAND).refusal is PlayRefusal.NOT_AN_OPPONENT
        decision = agrees(asked, REARHAND)

        assert decision.refusal is None
        assert decision.table.progress.give_up == GiveUpAsked(FOREHAND, offer=True)
        assert decision.table.hand is not None
        assert declines(decision.table).table.progress.give_up_demanded is Announcement.SCHNEIDER

    def test_his_no_ends_the_request_and_no_demand_is_raised(self):
        asked = gives_up(in_play(options=PARTNER_MUST_AGREE)).table

        decision = declines(asked, REARHAND)

        assert (decision.table.progress.give_up, decision.table.progress.give_up_demanded) == (None, Announcement.NONE)


class TestTheViewAfterARefusal:
    def test_every_viewer_reads_the_demanded_level_and_the_next_offer_demands_one_more(self):
        refusing = refused(in_play())
        offering = offered(refusing, REARHAND)

        views = [view_of(table, "account-forehand", NOBODY).hand.playing for table in (refusing, offering)]

        assert [(each.demanded, each.give_up and each.give_up.refusal_demands) for each in views] == [
            (Announcement.SCHNEIDER, None),
            (Announcement.SCHNEIDER, Announcement.SCHWARZ),
        ]


class TestAGiveUpAfterARefusal:
    def test_it_is_an_offer_again_and_a_refusal_raises_the_demand_further(self):
        table = refused(in_play())

        again = offered(table, REARHAND)

        assert declines(again).table.progress.give_up_demanded is Announcement.SCHWARZ

    def test_accepting_it_wins_at_the_demanded_level_as_announced(self):
        refusal_table = refused(in_play())
        announced_table = in_play(announcement=Announcement.SCHNEIDER, options=TableOptions())

        entry = the_only_entry(agrees(offered(refusal_table)).table)

        assert valued(entry) == valued(the_only_entry(gives_up(announced_table).table))
        assert entry.demanded is Announcement.SCHNEIDER


def play_on(table):
    """Every card the engine accepts, each the first in deck order, until the game ends."""
    for play in a_whole_game(table):
        if table.hand is None:
            break
        table = decide_card(table, actor_of(play.position), command(PlayCardCommand, table, card=play.card)).table
    return table


def shortened(table):
    asked = decide_shorten(table, actor_of(DECLARER), command(ShortenCommand, table, claim=Announcement.NONE)).table
    return agrees(agrees(asked, FOREHAND).table, REARHAND).table


def played_open(table):
    return decide_play_open(table, actor_of(FOREHAND), command(PlayOpenCommand, table)).table


def accepted_open_play(table):
    return agrees(played_open(table), DECLARER).table


def throws_down(position):
    return lambda table: decide_throw_down(table, actor_of(position), command(ThrowDownCommand, table)).table


ENDINGS = {
    "played out": (GameKind.HERZ, AFTER_THE_OPPONENTS_FIRST_TRICK, play_on),
    "the declarer gives up": (GameKind.HERZ, BEFORE_ANY_TRICK, lambda table: gives_up(table, DECLARER).table),
    "the declarer throws down": (GameKind.HERZ, BEFORE_ANY_TRICK, throws_down(DECLARER)),
    "the opponents throw down": (GameKind.HERZ, BEFORE_ANY_TRICK, throws_down(FOREHAND)),
    "a shortening": (GameKind.HERZ, BEFORE_ANY_TRICK, shortened),
    "an open play that leaves the declarer no trick": (GameKind.GRAND, AFTER_NINE_TRICKS, played_open),
    "a wrong open play the declarer accepts": (GameKind.HERZ, AFTER_THE_OPPONENTS_FIRST_TRICK, accepted_open_play),
}


class TestAfterARefusalWhateverEndsTheGame:
    @pytest.mark.parametrize(("kind", "cards", "ending"), ENDINGS.values(), ids=ENDINGS.keys())
    def test_the_game_is_valued_as_if_schneider_was_announced(self, kind, cards, ending):
        refusal_table = in_play(kind, demanded=Announcement.SCHNEIDER, cards=cards)
        announced_table = in_play(kind, announcement=Announcement.SCHNEIDER, cards=cards)

        entry = the_only_entry(ending(refusal_table))

        assert valued(entry) == valued(the_only_entry(ending(announced_table)))
        assert entry.demanded is Announcement.SCHNEIDER

    def test_the_game_is_won_only_at_the_demanded_level(self):
        game = a_game_the_declarer_wins_after_eight_tricks()
        refusal_table = a_game_the_declarer_wins_after_eight_tricks(demanded=Announcement.SCHNEIDER)

        assert the_only_entry(play_on(game)).won
        assert not the_only_entry(play_on(refusal_table)).won

    def test_a_schwarz_demand_ends_the_game_with_the_opponents_first_trick(self):
        table = in_play(demanded=Announcement.SCHWARZ)

        entry = the_only_entry(play_on(table))

        assert (len(entry.cards.tricks), entry.won, entry.demanded) == (1, False, Announcement.SCHWARZ)

    def test_a_game_not_played_from_hand_counts_no_hand_level(self):
        entry = the_only_entry(gives_up(in_play(hand=False, demanded=Announcement.SCHNEIDER), DECLARER).table)

        assert Level.HAND not in entry.levels
        assert Level.SCHNEIDER_ANNOUNCED in entry.levels


class TestAShorteningBelowTheDemand:
    def test_it_is_taken_and_lifted_to_the_demand(self):
        refusal_table = in_play(demanded=Announcement.SCHNEIDER)
        announced_table = in_play(announcement=Announcement.SCHNEIDER, options=TableOptions())

        asked = decide_shorten(
            refusal_table, actor_of(DECLARER), command(ShortenCommand, refusal_table, claim=Announcement.NONE)
        )

        assert asked.refusal is None
        assert asked.table.progress.give_up == ShorteningAsked(DECLARER, Announcement.NONE)
        assert valued(the_only_entry(shortened(refusal_table))) == valued(the_only_entry(shortened(announced_table)))
