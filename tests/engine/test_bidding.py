import pytest

from skat.engine.bidding import (
    LOWEST_BID,
    VALID_BIDS,
    Auction,
    AuctionStep,
    Bid,
    BidOutcome,
    BidRefusal,
    Declared,
    Hold,
    Pass,
    PassedIn,
    Play,
    auction_after,
    auction_step,
    bid,
    bids_ahead,
    hold,
    pass_,
    play,
)
from skat.engine.deal import Position

FORE, MID, REAR = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND


def run(*steps: tuple) -> BidOutcome:
    outcome = BidOutcome(Auction.start())
    for step in steps:
        action, position, *value = step
        outcome = action(outcome.auction, position, *value)
        assert outcome.refusal is None, step
    return outcome


def declared(outcome: BidOutcome, position: Position, value: int) -> None:
    assert outcome.auction.result == Declared(position, value)


def refused(outcome: BidOutcome, reason: BidRefusal, before: Auction) -> None:
    assert outcome.refusal is reason
    assert outcome.auction == before


def test_lowest_bid_is_18_and_highest_is_264() -> None:
    assert VALID_BIDS[0] == LOWEST_BID == 18
    assert VALID_BIDS[-1] == 264


def test_valid_bids_are_the_63_game_values_from_18_to_264() -> None:
    assert len(VALID_BIDS) == 63
    assert tuple(sorted(set(VALID_BIDS))) == VALID_BIDS
    assert VALID_BIDS[-3:] == (216, 240, 264)
    assert {23, 24} <= set(VALID_BIDS)
    assert not {19, 21, 25, 26} & set(VALID_BIDS)


def test_forehand_invites_middlehand_who_bids_and_forehand_holds_or_passes() -> None:
    outcome = run((bid, MID, 18), (hold, FORE), (bid, MID, 20), (pass_, FORE), (pass_, REAR))
    declared(outcome, MID, 20)


def test_a_bidder_may_skip_values() -> None:
    run((bid, MID, 22))
    run((bid, MID, 18), (hold, FORE), (bid, MID, 24))


@pytest.mark.parametrize("value", [17, 19, 265])
def test_a_bid_that_is_no_game_value_is_refused(value: int) -> None:
    start = Auction.start()
    refused(bid(start, MID, value), BidRefusal.INVALID_VALUE, start)


def test_rearhand_continues_against_middlehands_bid_after_forehand_passes() -> None:
    outcome = run((bid, MID, 20), (pass_, FORE), (bid, REAR, 22), (pass_, MID))
    declared(outcome, REAR, 22)


def test_rearhand_must_bid_above_middlehands_bid() -> None:
    before = run((bid, MID, 20), (pass_, FORE)).auction
    refused(bid(before, REAR, 20), BidRefusal.NOT_ABOVE_STANDING, before)
    assert bid(before, REAR, 22).refusal is None


def test_rearhand_bids_against_forehand_when_middlehand_passes_at_once() -> None:
    outcome = run((pass_, MID), (bid, REAR, 18), (hold, FORE), (bid, REAR, 20), (pass_, FORE))
    declared(outcome, REAR, 20)


def test_rearhand_must_bid_above_the_bid_forehand_held() -> None:
    before = run((bid, MID, 20), (hold, FORE), (pass_, MID)).auction
    refused(bid(before, REAR, 20), BidRefusal.NOT_ABOVE_STANDING, before)
    assert bid(before, REAR, 22).refusal is None


def test_forehand_who_held_is_declarer_when_rearhand_passes_against_him() -> None:
    declared(run((pass_, MID), (bid, REAR, 18), (hold, FORE), (pass_, REAR)), FORE, 18)


def test_middlehand_who_held_is_declarer_when_rearhand_passes() -> None:
    outcome = run((bid, MID, 20), (pass_, FORE), (bid, REAR, 22), (hold, MID), (pass_, REAR))
    declared(outcome, MID, 22)


def test_forehand_holding_middlehands_highest_bid_is_declarer_when_rearhand_passes() -> None:
    declared(run((bid, MID, 20), (hold, FORE), (pass_, MID), (pass_, REAR)), FORE, 20)


ACTIONS = [
    lambda auction, position: pass_(auction, position),
    lambda auction, position: hold(auction, position),
    lambda auction, position: bid(auction, position, 264),
    lambda auction, position: play(auction, position),
]


@pytest.mark.parametrize("act", ACTIONS)
def test_a_position_that_passed_cannot_act_again(act) -> None:
    before = run((bid, MID, 20), (pass_, FORE)).auction
    refused(act(before, FORE), BidRefusal.ALREADY_PASSED, before)


@pytest.mark.parametrize("act", ACTIONS)
def test_nothing_is_taken_back_after_the_auction_is_over(act) -> None:
    before = run((pass_, MID), (pass_, REAR), (pass_, FORE)).auction
    refused(act(before, MID), BidRefusal.OVER, before)
    over_with_declarer = run((bid, MID, 20), (pass_, FORE), (pass_, REAR)).auction
    refused(act(over_with_declarer, MID), BidRefusal.OVER, over_with_declarer)


def test_a_bid_cannot_be_taken_back_by_bidding_lower() -> None:
    before = run((bid, MID, 22), (hold, FORE)).auction
    refused(bid(before, MID, 20), BidRefusal.NOT_ABOVE_STANDING, before)


def test_a_hold_with_no_bid_standing_is_the_wrong_action() -> None:
    start = Auction.start()
    refused(hold(start, MID), BidRefusal.WRONG_ACTION, start)


def test_a_second_hold_in_a_row_is_the_wrong_action() -> None:
    before = run((bid, MID, 18), (hold, FORE)).auction
    refused(hold(before, MID), BidRefusal.WRONG_ACTION, before)


def test_a_play_while_a_bid_stands_is_the_wrong_action() -> None:
    before = run((bid, MID, 18)).auction
    refused(play(before, FORE), BidRefusal.WRONG_ACTION, before)


def test_forehand_plays_at_18_when_middlehand_and_rearhand_bid_nothing() -> None:
    declared(run((pass_, MID), (pass_, REAR), (play, FORE)), FORE, LOWEST_BID)


@pytest.mark.parametrize("act", [pass_, play])
def test_forehand_cannot_act_before_middlehand_has(act) -> None:
    start = Auction.start()
    refused(act(start, FORE), BidRefusal.NOT_YOUR_TURN, start)


@pytest.mark.parametrize("act", [pass_, play])
def test_forehand_cannot_act_before_rearhand_when_middlehand_passed_at_once(act) -> None:
    before = run((pass_, MID)).auction
    refused(act(before, FORE), BidRefusal.NOT_YOUR_TURN, before)


def test_the_hand_is_passed_in_when_all_three_pass() -> None:
    outcome = run((pass_, MID), (pass_, REAR), (pass_, FORE))
    assert outcome.auction.result == PassedIn()


@pytest.mark.parametrize("act", [lambda a, p: bid(a, p, 18), pass_])
def test_rearhand_cannot_act_while_middlehand_and_forehand_are_bidding(act) -> None:
    start = Auction.start()
    refused(act(start, REAR), BidRefusal.NOT_YOUR_TURN, start)
    held = run((bid, MID, 18)).auction
    refused(act(held, REAR), BidRefusal.NOT_YOUR_TURN, held)


def test_refusals_are_checked_in_order() -> None:
    over = run((pass_, MID), (pass_, REAR), (pass_, FORE)).auction
    assert bid(over, FORE, 19).refusal is BidRefusal.OVER
    passed_first = run((bid, MID, 20), (pass_, FORE)).auction
    assert bid(passed_first, FORE, 19).refusal is BidRefusal.ALREADY_PASSED
    assert hold(Auction.start(), FORE).refusal is BidRefusal.NOT_YOUR_TURN
    bid_standing = run((bid, MID, 20)).auction
    assert bid(bid_standing, FORE, 19).refusal is BidRefusal.WRONG_ACTION
    held = run((bid, MID, 20), (hold, FORE)).auction
    assert bid(held, MID, 19).refusal is BidRefusal.INVALID_VALUE


@pytest.mark.parametrize(
    ("steps", "result", "standing", "passed"),
    [
        pytest.param(
            (Bid(MID, 18), Hold(FORE), Bid(MID, 20), Pass(FORE)),
            None,
            20,
            frozenset({FORE}),
            id="rearhand-still-to-act",
        ),
        pytest.param(
            (Pass(MID), Pass(REAR), Play(FORE)), Declared(FORE, 18), None, frozenset({MID, REAR}), id="forehand-plays"
        ),
        pytest.param(
            (Pass(MID), Pass(REAR), Pass(FORE)), PassedIn(), None, frozenset({MID, REAR, FORE}), id="passed-in"
        ),
    ],
)
def test_a_log_of_steps_leads_to_the_auction_it_names(
    steps: tuple[AuctionStep, ...],
    result: Declared | PassedIn | None,
    standing: int | None,
    passed: frozenset[Position],
) -> None:
    auction = auction_after(steps)

    assert (auction.result, auction.standing, auction.passed) == (result, standing, passed)


@pytest.mark.parametrize(
    ("step", "reason"),
    [
        pytest.param(Pass(FORE), BidRefusal.NOT_YOUR_TURN, id="not-your-turn"),
        pytest.param(Hold(MID), BidRefusal.WRONG_ACTION, id="wrong-action"),
        pytest.param(Bid(MID, 19), BidRefusal.INVALID_VALUE, id="invalid-value"),
        pytest.param(Play(MID), BidRefusal.WRONG_ACTION, id="play-before-both-passed"),
    ],
)
def test_a_step_the_rules_refuse_leaves_the_auction_and_names_why(step: AuctionStep, reason: BidRefusal) -> None:
    start = Auction.start()

    refused(auction_step(start, step), reason, start)


def test_a_log_the_rules_refuse_raises_and_names_the_step_and_the_reason() -> None:
    corrupt = (Bid(MID, 18), Pass(REAR))

    with pytest.raises(ValueError, match="step 2 refused: not-your-turn"):
        auction_after(corrupt)


@pytest.mark.parametrize(
    ("steps", "ahead"),
    [
        pytest.param((), {MID: True, REAR: True, FORE: False}, id="at-the-start-middlehand-bids-and-rearhand-follows"),
        pytest.param(
            ((bid, MID, 18),), {MID: True, REAR: True, FORE: False}, id="at-an-answer-the-bidder-still-has-his-turn"
        ),
        pytest.param(
            ((pass_, MID),), {MID: False, REAR: True, FORE: False}, id="a-seat-that-passed-has-none-and-rearhand-bids"
        ),
        pytest.param(
            ((bid, MID, 18), (pass_, FORE)),
            {MID: False, REAR: True, FORE: False},
            id="the-responder-of-the-second-pair-has-none",
        ),
        pytest.param(
            ((bid, MID, 18), (pass_, FORE), (bid, REAR, 20), (hold, MID)),
            {MID: False, REAR: True, FORE: False},
            id="rearhand-bids-on-in-the-second-pair",
        ),
        pytest.param(
            ((pass_, MID), (pass_, REAR)),
            {MID: False, REAR: False, FORE: False},
            id="forehands-choice-has-no-bid-ahead",
        ),
        pytest.param(
            ((bid, MID, 18), (pass_, FORE), (pass_, REAR)),
            {MID: False, REAR: False, FORE: False},
            id="a-declared-auction-has-none",
        ),
    ],
)
def test_a_turn_to_bid_lies_ahead_of_the_bidder_now_and_of_rearhand_in_the_first_pair(steps, ahead) -> None:
    auction = run(*steps).auction

    assert {position: bids_ahead(auction, position) for position in (MID, REAR, FORE)} == ahead
