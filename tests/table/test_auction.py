import random
from dataclasses import astuple
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from skat.engine.bidding import (
    LOWEST_BID,
    VALID_BIDS,
    Auction,
    AuctionStep,
    Awaiting,
    Bid,
    BidRefusal,
    Declared,
    Hold,
    Pass,
    PassedIn,
    Play,
)
from skat.engine.deal import Position, next_dealer
from skat.engine.games import GameKind
from skat.engine.value import game_values
from skat.table.auction import (
    AuctionAction,
    AuctionCommand,
    AuctionDeclared,
    AuctionView,
    AuctionWord,
    action_of,
    auction_view_of,
    step_of,
)
from skat.table.auction_plans import AUCTION_STEP
from skat.table.hand_state import auction_of
from skat.table.records import Actor, Occupant, Refusal, SitDown, StandUp, parsed_refusal
from skat.table.rules import STAND_UP
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.seated_auction import ANNA, BEN, DORA, Seated, open_table, seat_three

if TYPE_CHECKING:
    from tests.support.fake_tables import FakeTableStore


class TestRefusalOrder:
    def test_no_hand_comes_before_not_seated(self, service: TableService) -> None:
        table_id = open_table(service)
        command = AuctionCommand("command-1", table_id, 1, AuctionAction.PASS, None)

        result = service.run(AUCTION_STEP, BEN, command, streaming())

        assert result is not None
        assert result.refusal is Refusal.NO_HAND

    def test_not_seated_comes_before_a_stale_version(self, seated: Seated) -> None:
        result = seated.send(DORA, AuctionAction.PASS, version=seated.table().version - 1)

        assert result.refusal is Refusal.NOT_SEATED

    def test_a_stale_version_comes_before_the_engines_reason(self, seated: Seated) -> None:
        result = seated.send(seated.forehand, AuctionAction.PASS, version=seated.table().version - 1)

        assert result.refusal is Refusal.STALE_VERSION

    def test_the_engines_reason_comes_last(self, seated: Seated) -> None:
        result = seated.send(seated.forehand, AuctionAction.PASS)

        assert result.refusal is BidRefusal.NOT_YOUR_TURN


class TestStep:
    def test_an_accepted_step_is_appended_at_the_actors_position_and_bumps_the_version_by_one(
        self, seated: Seated
    ) -> None:
        before = seated.table().version

        result = seated.send(seated.middlehand, AuctionAction.BID, value=18)

        assert result.refusal is None
        assert seated.table().progress.auction == (Bid(Position.MIDDLEHAND, 18),)
        assert seated.table().version == before + 1
        assert result.view.version == before + 1

    def test_a_refused_step_leaves_the_steps_and_the_version(self, seated: Seated) -> None:
        before = seated.table()

        result = seated.send(seated.middlehand, AuctionAction.BID, value=19)

        assert result.refusal is BidRefusal.INVALID_VALUE
        assert seated.table() == before

    def test_the_fold_reads_the_declarer_from_the_steps(self, seated: Seated) -> None:
        seated.send(seated.middlehand, AuctionAction.PASS, command_id="command-a")
        seated.send(seated.rearhand, AuctionAction.PASS, command_id="command-b")
        seated.send(seated.forehand, AuctionAction.PLAY, command_id="command-c")

        assert auction_of(seated.table()).result == Declared(Position.FOREHAND, 18)

    def test_a_table_without_steps_folds_to_the_start_of_the_auction(self, seated: Seated) -> None:
        assert auction_of(seated.table()) == Auction.start()


class AlwaysDrawsSeatOne(random.Random):
    """Draws seat 1, so a second deal that drew instead of rotating would name seat 1 again."""

    def choice(self, seq):
        return seq[0]


THIRD_PASS = "pass-forehand"


def two_pass(seated: Seated) -> None:
    seated.send(seated.middlehand, AuctionAction.PASS, command_id="pass-middlehand")
    seated.send(seated.rearhand, AuctionAction.PASS, command_id="pass-rearhand")


def pass_in(seated: Seated):
    two_pass(seated)
    return seated.send(seated.forehand, AuctionAction.PASS, command_id=THIRD_PASS)


class TestPassedIn:
    def test_the_third_pass_ends_the_hand_keeps_the_steps_and_bumps_the_version_once(self, seated: Seated) -> None:
        two_pass(seated)
        version = seated.table().version

        result = seated.send(seated.forehand, AuctionAction.PASS, command_id=THIRD_PASS)

        assert result.refusal is None
        assert seated.table().hand is None
        assert auction_of(seated.table()).result == PassedIn()
        assert seated.table().version == version + 1

    def test_the_answer_says_passed_in_and_names_the_next_dealer(self, seated: Seated) -> None:
        result = pass_in(seated)

        assert result.view.hand is None
        assert result.view.passed_in.next_dealer_seat == next_dealer(seated.table().dealer)

    @pytest.mark.parametrize(
        ("action", "value"),
        [
            pytest.param(AuctionAction.BID, 18, id="bid"),
            pytest.param(AuctionAction.HOLD, None, id="hold"),
            pytest.param(AuctionAction.PASS, None, id="pass"),
            pytest.param(AuctionAction.PLAY, None, id="play"),
        ],
    )
    def test_every_auction_step_after_the_hand_ended_is_no_hand(
        self, seated: Seated, action: AuctionAction, value: int | None
    ) -> None:
        pass_in(seated)
        before = seated.table()

        result = seated.send(seated.middlehand, action, value=value, command_id="after-the-end")

        assert result.refusal is Refusal.NO_HAND
        assert seated.table() == before

    def test_the_same_third_pass_again_is_the_same_answer_with_no_bump_and_no_new_pause(
        self, seated: Seated, store: FakeTableStore
    ) -> None:
        two_pass(seated)
        version = seated.table().version
        first = seated.send(seated.forehand, AuctionAction.PASS, command_id=THIRD_PASS)
        after_first = seated.table()
        pause = dict(store.next_deals)
        store.clock = lambda: datetime.now(UTC) + timedelta(hours=1)

        again = seated.send(seated.forehand, AuctionAction.PASS, version=version, command_id=THIRD_PASS)

        assert (again.view, again.refusal) == (first.view, first.refusal)
        assert seated.table() == after_first
        assert store.next_deals == pause

    def test_only_the_command_that_ended_the_hand_stores_the_pause_before_the_next_deal(
        self, seated: Seated, store: FakeTableStore
    ) -> None:
        seated.send(seated.middlehand, AuctionAction.PASS, command_id="pass-middlehand")
        seated.send(seated.forehand, AuctionAction.PASS, command_id="out-of-turn")
        seated.send(seated.rearhand, AuctionAction.PASS, command_id="pass-rearhand")
        assert store.next_deals == {}

        seated.send(seated.forehand, AuctionAction.PASS, command_id=THIRD_PASS)

        assert set(store.next_deals) == {seated.table_id}

    def test_standing_up_works_again_and_the_next_dealer_is_gone(self, seated: Seated) -> None:
        pass_in(seated)

        result = seated.service.run(STAND_UP, seated.forehand, StandUp("stand", seated.table_id), streaming())

        assert result.refusal is None
        assert result.view.passed_in is not None
        assert result.view.passed_in.next_dealer_seat is None

    def test_the_sit_that_fills_the_third_chair_deals_by_the_next_dealer_without_a_draw_and_empties_the_auction(
        self, store: FakeTableStore
    ) -> None:
        seated = seat_three(TableService(store, random_source=AlwaysDrawsSeatOne()), store)
        first_dealer = seated.table().dealer
        pass_in(seated)
        seated.service.run(STAND_UP, seated.forehand, StandUp("stand", seated.table_id), streaming())
        version = seated.table().version

        result = seated.service.sit(DORA, SitDown("fills-the-third", seated.table_id, 2), streaming())

        assert first_dealer == 1
        assert seated.table().dealer == 2
        assert seated.table().hand is not None
        assert seated.table().progress.auction == ()
        assert result.view.passed_in is None
        assert seated.table().version == version + 1

    def test_the_new_hand_starts_a_fresh_auction(self, store: FakeTableStore) -> None:
        seated = seat_three(TableService(store, random_source=AlwaysDrawsSeatOne()), store)
        pass_in(seated)
        seated.service.run(STAND_UP, seated.forehand, StandUp("stand", seated.table_id), streaming())
        seated.service.sit(DORA, SitDown("fills-the-third", seated.table_id, 2), streaming())
        new_middlehand = ANNA

        result = seated.send(new_middlehand, AuctionAction.BID, value=18, command_id="new-bid")

        assert result.refusal is None
        assert seated.table().progress.auction == (Bid(Position.MIDDLEHAND, 18),)


class TestRefusalParser:
    @pytest.mark.parametrize("refusal", [*Refusal, *BidRefusal], ids=str)
    def test_reads_every_owner_s_token_back_to_its_own_enum(self, refusal: Refusal | BidRefusal) -> None:
        assert parsed_refusal(refusal.value) is refusal

    def test_a_token_no_owner_knows_raises(self) -> None:
        with pytest.raises(KeyError):
            parsed_refusal("no-such-reason")


class TestStepOfAction:
    @pytest.mark.parametrize(
        ("action", "value", "step"),
        [
            pytest.param(AuctionAction.BID, 22, Bid(Position.MIDDLEHAND, 22), id="bid"),
            pytest.param(AuctionAction.HOLD, None, Hold(Position.MIDDLEHAND), id="hold"),
            pytest.param(AuctionAction.PASS, None, Pass(Position.MIDDLEHAND), id="pass"),
            pytest.param(AuctionAction.PLAY, None, Play(Position.MIDDLEHAND), id="play"),
        ],
    )
    def test_an_action_and_its_step_name_each_other(
        self, action: AuctionAction, value: int | None, step: AuctionStep
    ) -> None:
        assert step_of(action, value, Position.MIDDLEHAND) == step
        assert action_of(step) is action


class TestAuctionView:
    def auction_for(self, seated: Seated, viewer: Actor) -> AuctionView:
        return auction_view_of(seated.table(), viewer.account_id, seated.table().dealer, waiting=False)

    def seat_of(self, seated: Seated, actor: Actor) -> int:
        return next(chair.seat for chair in seated.table().chairs if chair.occupant == Occupant(*astuple(actor)))

    def play_out(self, seated: Seated, script: list[tuple[str, AuctionAction, int | None]]) -> None:
        for index, (who, action, value) in enumerate(script):
            result = seated.send(getattr(seated, who), action, value=value, command_id=f"command-view-{index}")
            assert result.refusal is None

    def test_a_dealt_hand_awaits_the_middlehands_bid_and_only_they_may_name_every_valid_bid(
        self, seated: Seated
    ) -> None:
        for viewer in (seated.forehand, seated.rearhand, DORA):
            assert self.auction_for(seated, viewer).values == ()

        view = self.auction_for(seated, seated.middlehand)

        assert view.turn_seat == self.seat_of(seated, seated.middlehand)
        assert view.awaiting is Awaiting.BID
        assert view.standing is None
        assert view.words == ()
        assert view.declared is None
        assert view.values == VALID_BIDS

    def test_a_bid_hands_the_turn_to_the_responder_and_lists_no_value_for_anyone(self, seated: Seated) -> None:
        self.play_out(seated, [("middlehand", AuctionAction.BID, 20)])

        for viewer in (seated.forehand, seated.middlehand, seated.rearhand, DORA):
            view = self.auction_for(seated, viewer)
            assert view.turn_seat == self.seat_of(seated, seated.forehand)
            assert view.awaiting is Awaiting.ANSWER
            assert view.standing == 20
            assert view.values == ()
            assert view.words == (AuctionWord(self.seat_of(seated, seated.middlehand), AuctionAction.BID, 20),)

    def test_a_hold_keeps_the_standing_bid_as_its_value_and_the_next_bid_lists_only_higher_values(
        self, seated: Seated
    ) -> None:
        self.play_out(seated, [("middlehand", AuctionAction.BID, 20), ("forehand", AuctionAction.HOLD, None)])

        view = self.auction_for(seated, seated.middlehand)

        assert view.turn_seat == self.seat_of(seated, seated.middlehand)
        assert view.awaiting is Awaiting.BID
        assert view.values == tuple(value for value in VALID_BIDS if value > 20)
        assert AuctionWord(self.seat_of(seated, seated.forehand), AuctionAction.HOLD, 20) in view.words

    def test_a_chairs_word_is_its_latest_and_a_hold_keeps_the_value_it_answered(self, seated: Seated) -> None:
        self.play_out(
            seated,
            [
                ("middlehand", AuctionAction.BID, 20),
                ("forehand", AuctionAction.HOLD, None),
                ("middlehand", AuctionAction.BID, 23),
            ],
        )

        words = self.auction_for(seated, DORA).words

        assert set(words) == {
            AuctionWord(self.seat_of(seated, seated.middlehand), AuctionAction.BID, 23),
            AuctionWord(self.seat_of(seated, seated.forehand), AuctionAction.HOLD, 20),
        }
        assert [word.seat for word in words] == sorted(word.seat for word in words)

    def test_after_two_passes_forehand_awaits_to_play_and_both_words_are_passes(self, seated: Seated) -> None:
        self.play_out(seated, [("middlehand", AuctionAction.PASS, None), ("rearhand", AuctionAction.PASS, None)])

        view = self.auction_for(seated, seated.forehand)

        assert view.turn_seat == self.seat_of(seated, seated.forehand)
        assert view.awaiting is Awaiting.PLAY
        assert view.values == ()
        assert {(word.seat, word.action, word.value) for word in view.words} == {
            (self.seat_of(seated, seated.middlehand), AuctionAction.PASS, None),
            (self.seat_of(seated, seated.rearhand), AuctionAction.PASS, None),
        }

    def test_a_played_auction_is_declared_at_the_lowest_bid_and_nobody_has_a_turn(self, seated: Seated) -> None:
        self.play_out(
            seated,
            [
                ("middlehand", AuctionAction.PASS, None),
                ("rearhand", AuctionAction.PASS, None),
                ("forehand", AuctionAction.PLAY, None),
            ],
        )

        view = self.auction_for(seated, seated.forehand)
        forehand_seat = self.seat_of(seated, seated.forehand)

        assert view.turn_seat is None
        assert view.awaiting is None
        assert view.declared == AuctionDeclared(forehand_seat, LOWEST_BID)
        assert AuctionWord(forehand_seat, AuctionAction.PLAY, LOWEST_BID) in view.words

    def test_a_bid_that_won_the_auction_is_declared_at_its_value(self, seated: Seated) -> None:
        self.play_out(
            seated,
            [
                ("middlehand", AuctionAction.BID, 20),
                ("forehand", AuctionAction.PASS, None),
                ("rearhand", AuctionAction.PASS, None),
            ],
        )

        view = self.auction_for(seated, DORA)

        assert view.turn_seat is None
        assert view.declared == AuctionDeclared(self.seat_of(seated, seated.middlehand), 20)

    def test_three_passes_leave_no_turn_no_awaiting_and_no_declarer(self, seated: Seated) -> None:
        self.play_out(
            seated,
            [
                ("middlehand", AuctionAction.PASS, None),
                ("rearhand", AuctionAction.PASS, None),
                ("forehand", AuctionAction.PASS, None),
            ],
        )

        view = self.auction_for(seated, seated.forehand)

        assert (view.turn_seat, view.awaiting, view.declared) == (None, None, None)
        assert len(view.words) == 3

    def test_only_a_seated_viewer_reads_what_their_own_ten_cards_reach_and_only_while_the_auction_runs(
        self, seated: Seated
    ) -> None:
        hands = seated.table().hand.hands
        reached = {
            seated.forehand: game_values(hands[Position.FOREHAND]),
            seated.middlehand: game_values(hands[Position.MIDDLEHAND]),
            seated.rearhand: game_values(hands[Position.REARHAND]),
            DORA: (),
        }

        assert {viewer: self.auction_for(seated, viewer).hand_values for viewer in reached} == reached
        assert all(len(values) == len(GameKind) for viewer, values in reached.items() if viewer is not DORA)

        self.play_out(
            seated,
            [
                ("middlehand", AuctionAction.PASS, None),
                ("rearhand", AuctionAction.PASS, None),
                ("forehand", AuctionAction.PLAY, None),
            ],
        )

        assert {self.auction_for(seated, viewer).hand_values for viewer in reached} == {()}

    @pytest.mark.parametrize(
        ("script", "ahead"),
        [
            pytest.param([], (False, True, True, False), id="at-the-start"),
            pytest.param(
                [("middlehand", AuctionAction.PASS, None)],
                (False, False, True, False),
                id="once-the-bidder-passed-only-rearhand-bids-ahead",
            ),
            pytest.param(
                [("middlehand", AuctionAction.PASS, None), ("rearhand", AuctionAction.PASS, None)],
                (False, False, False, False),
                id="once-two-passed-nobody-bids-ahead",
            ),
        ],
    )
    def test_only_a_seated_viewer_with_a_turn_to_bid_ahead_reads_it(self, seated: Seated, script, ahead) -> None:
        self.play_out(seated, script)
        viewers = (seated.forehand, seated.middlehand, seated.rearhand, DORA)

        assert tuple(self.auction_for(seated, viewer).bids_ahead for viewer in viewers) == ahead

    def test_seated_and_watching_viewers_see_the_same_words_turn_facing_seat_and_standing(self, seated: Seated) -> None:
        self.play_out(seated, [("middlehand", AuctionAction.BID, 22), ("forehand", AuctionAction.HOLD, None)])

        views = [
            self.auction_for(seated, viewer) for viewer in (seated.forehand, seated.middlehand, seated.rearhand, DORA)
        ]

        assert {(view.words, view.turn_seat, view.facing_seat, view.standing) for view in views} == {
            (views[0].words, views[0].turn_seat, views[0].facing_seat, views[0].standing)
        }

    @pytest.mark.parametrize(
        ("script", "faced"),
        [
            pytest.param([], "forehand", id="the-middlehand-bids-against-the-forehand"),
            pytest.param([("middlehand", AuctionAction.BID, 18)], "middlehand", id="the-forehand-answers-the-bidder"),
            pytest.param(
                [("middlehand", AuctionAction.BID, 18), ("forehand", AuctionAction.HOLD, None)],
                "forehand",
                id="after-a-hold-the-bidder-faces-the-forehand-again",
            ),
            pytest.param(
                [("middlehand", AuctionAction.PASS, None)], "forehand", id="the-rearhand-bids-against-the-forehand"
            ),
            pytest.param(
                [("middlehand", AuctionAction.BID, 18), ("forehand", AuctionAction.PASS, None)],
                "middlehand",
                id="the-rearhand-bids-against-the-surviving-middlehand",
            ),
            pytest.param(
                [("middlehand", AuctionAction.PASS, None), ("rearhand", AuctionAction.BID, 18)],
                "rearhand",
                id="the-forehand-answers-the-rearhand",
            ),
            pytest.param(
                [("middlehand", AuctionAction.PASS, None), ("rearhand", AuctionAction.PASS, None)],
                None,
                id="the-forehand-takes-18-alone",
            ),
            pytest.param(
                [
                    ("middlehand", AuctionAction.PASS, None),
                    ("rearhand", AuctionAction.PASS, None),
                    ("forehand", AuctionAction.PLAY, None),
                ],
                None,
                id="the-auction-is-over",
            ),
        ],
    )
    def test_the_facing_seat_is_the_one_the_player_on_turn_bids_against_or_answers(
        self, seated: Seated, script: list[tuple[str, AuctionAction, int | None]], faced: str | None
    ) -> None:
        self.play_out(seated, script)

        view = self.auction_for(seated, DORA)

        assert view.facing_seat == (None if faced is None else self.seat_of(seated, getattr(seated, faced)))
