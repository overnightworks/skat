import random
from dataclasses import replace

import pytest

from skat.engine.bidding import Pass
from skat.engine.bock import BockRounds
from skat.engine.deal import Position, deal
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.table.records import (
    Actor,
    Chair,
    HandProgress,
    NewHand,
    NextSettings,
    Occupant,
    OccupantKind,
    Refusal,
    Series,
    TableId,
    TableOptions,
    TableRecord,
    TableStyle,
    Visibility,
)
from skat.table.rules import (
    Attendance,
    EmptyWait,
    PresenceStep,
    dealt_next,
    decide_free_chair,
    decide_sit,
    decide_stand,
    empty_step,
    hand_runs,
    hold_frees_chair,
    next_deal_due,
    presence_step,
    present_at,
    result_pending,
    seat_of,
    series_over,
    sit_deals,
    waits_for_a_person,
)
from tests.support.open_chairs import ready_seats
from tests.support.played_game import SAT_AT, an_end_proposal, an_entry

ANNA = Actor(account_id="account-anna", display_name="Anna")
BEN = Actor(account_id="account-ben", display_name="Ben")
CLEO = Actor(account_id="account-cleo", display_name="Cleo")
DORA = Actor(account_id="account-dora", display_name="Dora")
LEO = Actor(account_id="account-leo", display_name="Leo", kind=OccupantKind.AGENT)
MIA = Actor(account_id="account-mia", display_name="Mia", kind=OccupantKind.AGENT)
DRAWN = NewHand(dealer=2, hand=deal(random.Random(3)))  # noqa: S311 - a seeded source makes the deal reproducible


def table_with(*seated: tuple[int, Actor]) -> TableRecord:
    occupants = {seat: Occupant(actor.account_id, actor.display_name, actor.kind) for seat, actor in seated}
    return TableRecord(
        TableId("0" * 32),
        4,
        tuple(Chair(seat, occupants.get(seat)) for seat in (1, 2, 3)),
        dealer=None,
        hand=None,
        progress=HandProgress(),
        game_list=(),
        series=None,
        options=TableOptions(),
        bock=BockRounds.start(),
        visibility=Visibility.OPEN,
        style=TableStyle.KLASSIK,
    )


def occupants_of(table: TableRecord) -> list[str | None]:
    return [None if chair.occupant is None else chair.occupant.display_name for chair in table.chairs]


class TestSit:
    def test_seats_a_member_in_a_free_chair_and_bumps_the_version(self):
        decision = decide_sit(table_with((1, ANNA)), BEN, 3, None, SAT_AT)

        assert decision.refusal is None
        assert occupants_of(decision.table) == ["Anna", None, "Ben"]
        assert decision.table.version == 5

    @pytest.mark.parametrize("kind", list(OccupantKind))
    def test_seats_the_actor_with_the_kind_and_name_it_carries(self, kind):
        decision = decide_sit(table_with(), replace(BEN, display_name="Mozart", kind=kind), 2, None, SAT_AT)

        assert decision.table.chairs[1].occupant == Occupant("account-ben", "Mozart", kind)

    def test_refuses_a_taken_chair_and_names_who_holds_it(self):
        table = table_with((2, ANNA))

        decision = decide_sit(table, BEN, 2, None, SAT_AT)

        assert (decision.refusal, decision.holder) == (Refusal.SEAT_TAKEN, "Anna")
        assert decision.table == table

    def test_refuses_a_second_chair_to_a_seated_member(self):
        table = table_with((1, ANNA))

        decision = decide_sit(table, ANNA, 2, None, SAT_AT)

        assert decision.refusal is Refusal.ALREADY_SEATED
        assert decision.table == table

    def test_refuses_the_own_chair_as_taken(self):
        assert decide_sit(table_with((1, ANNA)), ANNA, 1, None, SAT_AT).refusal is Refusal.ALREADY_SEATED

    def test_keeps_every_chair_number(self):
        decision = decide_sit(table_with((1, ANNA)), BEN, 2, None, SAT_AT)

        assert [chair.seat for chair in decision.table.chairs] == [1, 2, 3]


class TestStand:
    def test_clears_only_the_own_chair_and_bumps_the_version(self):
        decision = decide_stand(table_with((1, ANNA), (2, BEN)), BEN)

        assert decision.refusal is None
        assert occupants_of(decision.table) == ["Anna", None, None]
        assert decision.table.version == 5

    def test_refuses_a_member_without_a_chair(self):
        table = table_with((1, ANNA))

        decision = decide_stand(table, BEN)

        assert decision.refusal is Refusal.NOT_SEATED
        assert decision.table == table

    @pytest.mark.parametrize("seat", [1, 2, 3])
    def test_a_chair_stood_from_keeps_its_number_for_the_next_to_sit(self, seat):
        stood = decide_stand(table_with((seat, ANNA)), ANNA).table

        assert occupants_of(decide_sit(stood, BEN, seat, None, SAT_AT).table)[seat - 1] == "Ben"


def running_hand() -> TableRecord:
    return replace(table_with((1, ANNA), (2, BEN), (3, CLEO)), dealer=DRAWN.dealer, hand=DRAWN.hand)


class TestDeal:
    @pytest.mark.parametrize("last_free", [1, 2, 3])
    def test_the_sit_in_the_last_free_chair_deals_the_drawn_hand_and_dealer_in_one_version_bump(self, last_free):
        others = [(seat, actor) for seat, actor in ((1, ANNA), (2, BEN), (3, CLEO)) if seat != last_free]
        table = table_with(*others)

        decision = decide_sit(table, DORA, last_free, DRAWN, SAT_AT)

        assert decision.refusal is None
        assert (decision.table.dealer, decision.table.hand) == (DRAWN.dealer, DRAWN.hand)
        assert all(chair.occupant is not None for chair in decision.table.chairs)
        assert decision.table.version == table.version + 1

    def test_the_sit_that_deals_after_a_passed_in_hand_replaces_the_hand_and_empties_the_auction_in_one_bump(self):
        steps = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
        table = replace(table_with((1, ANNA), (2, BEN)), dealer=1, progress=HandProgress(steps))

        decision = decide_sit(table, CLEO, 3, DRAWN, SAT_AT)

        assert (decision.table.dealer, decision.table.hand) == (DRAWN.dealer, DRAWN.hand)
        assert decision.table.progress == HandProgress()
        assert decision.table.version == table.version + 1

    @pytest.mark.parametrize("seated", [[], [(1, ANNA)]])
    def test_a_sit_that_leaves_a_chair_free_deals_nothing(self, seated):
        free = next(seat for seat in (1, 2, 3) if seat not in dict(seated))

        decision = decide_sit(table_with(*seated), CLEO, free, None, SAT_AT)

        assert (decision.table.dealer, decision.table.hand) == (None, None)

    def test_a_sit_while_a_hand_runs_is_seat_taken_and_deals_nothing_more(self):
        table = running_hand()

        decision = decide_sit(table, DORA, 2, NewHand(dealer=3, hand=deal(random.Random(4))), SAT_AT)  # noqa: S311 - a seeded source makes the deal reproducible

        assert (decision.refusal, decision.holder) == (Refusal.SEAT_TAKEN, "Ben")
        assert decision.table == table

    @pytest.mark.parametrize(
        ("table", "deals"),
        [
            pytest.param(table_with((1, ANNA)), False, id="two-chairs-free"),
            pytest.param(table_with((1, ANNA), (2, BEN)), True, id="one-chair-free"),
            pytest.param(running_hand(), False, id="a-hand-runs"),
        ],
    )
    def test_a_sit_deals_when_it_fills_the_last_free_chair_and_no_hand_runs(self, table, deals):
        assert sit_deals(table) is deals

    def test_a_hand_runs_while_the_table_holds_one_and_not_without(self):
        assert hand_runs(running_hand()) is True
        assert hand_runs(table_with((1, ANNA), (2, BEN))) is False

    @pytest.mark.parametrize("member", [ANNA, BEN, CLEO])
    def test_every_seated_member_stands_up_while_a_hand_runs_and_the_chair_opens_for_the_hand(self, member):
        table = running_hand()

        decision = decide_stand(table, member)

        assert decision.refusal is None
        assert seat_of(decision.table, member.account_id) is None
        assert (decision.table.version, decision.table.hand) == (table.version + 1, table.hand)

    def test_a_member_without_a_chair_is_not_seated_even_while_a_hand_runs(self):
        assert decide_stand(running_hand(), DORA).refusal is Refusal.NOT_SEATED


class TestFreeChair:
    def test_frees_only_the_away_members_chair_keeps_every_number_and_bumps_the_version(self):
        decision = decide_free_chair(table_with((1, ANNA), (2, BEN)), BEN.account_id)

        assert decision.refusal is None
        assert occupants_of(decision.table) == ["Anna", None, None]
        assert [chair.seat for chair in decision.table.chairs] == [1, 2, 3]
        assert decision.table.version == 5

    def test_changes_nothing_for_a_member_who_no_longer_holds_a_chair(self):
        table = table_with((1, ANNA))

        decision = decide_free_chair(table, BEN.account_id)

        assert decision.refusal is Refusal.NOT_SEATED
        assert decision.table == table


ALL_THREE = frozenset({ANNA.account_id, BEN.account_id, CLEO.account_id})


def passed_in() -> TableRecord:
    steps = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
    return replace(table_with((1, ANNA), (2, BEN), (3, CLEO)), dealer=2, progress=HandProgress(steps))


def played_out() -> TableRecord:
    """The record the thirtieth card leaves: no hand, no steps, the dealer and one entry."""
    return replace(table_with((1, ANNA), (2, BEN), (3, CLEO)), dealer=2, game_list=(an_entry(),))


class TestTheAwayHold:
    def test_frees_a_chair_at_a_table_on_which_no_hand_was_dealt(self):
        assert hold_frees_chair(table_with((1, ANNA), (2, BEN))) is True

    @pytest.mark.parametrize(
        "table",
        [
            pytest.param(running_hand(), id="during-a-hand"),
            pytest.param(passed_in(), id="after-a-passed-in-hand"),
            pytest.param(played_out(), id="at-a-result"),
            pytest.param(replace(played_out(), series=Series(3, 3)), id="at-a-series-end"),
        ],
    )
    def test_frees_no_chair_at_a_table_on_which_a_hand_was_dealt_in_any_phase(self, table):
        assert hold_frees_chair(table) is False


class TestResultPending:
    @pytest.mark.parametrize(
        ("table", "pending"),
        [
            pytest.param(played_out(), True, id="a-played-game"),
            pytest.param(replace(passed_in(), game_list=(an_entry(),)), False, id="a-pass-in-after-a-played-game"),
            pytest.param(passed_in(), False, id="a-pass-in-alone"),
            pytest.param(replace(running_hand(), game_list=(an_entry(),)), False, id="a-hand-runs"),
            pytest.param(replace(played_out(), dealer=None), False, id="no-dealer"),
            pytest.param(replace(played_out(), game_list=()), False, id="no-entry"),
        ],
    )
    def test_holds_with_no_hand_a_dealer_an_entry_and_no_auction_steps(self, table, pending):
        assert result_pending(table) is pending

    def test_a_seated_member_stands_up_and_the_list_stays(self):
        table = played_out()

        decision = decide_stand(table, BEN)

        assert decision.refusal is None
        assert occupants_of(decision.table) == [ANNA.display_name, None, CLEO.display_name]
        assert decision.table.game_list == table.game_list


def ready_at(table: TableRecord, *seats: int) -> TableRecord:
    return replace(table, chairs=tuple(replace(chair, ready=chair.seat in seats) for chair in table.chairs))


def at_the_series_end(table: TableRecord, *seats: int) -> TableRecord:
    return replace(ready_at(table, *seats), series=Series(3, 3))


class TestNextDeal:
    @pytest.mark.parametrize(
        ("table", "connected", "due"),
        [
            pytest.param(passed_in(), ALL_THREE, True, id="all-three-connected"),
            pytest.param(played_out(), ALL_THREE, False, id="a-result-pending"),
            pytest.param(
                replace(passed_in(), game_list=(an_entry(),)), ALL_THREE, True, id="a-pass-in-after-a-played-game"
            ),
            pytest.param(passed_in(), ALL_THREE | {DORA.account_id}, True, id="a-watcher-as-well"),
            pytest.param(passed_in(), ALL_THREE - {CLEO.account_id}, False, id="one-member-away"),
            pytest.param(
                replace(passed_in(), chairs=table_with((1, ANNA), (2, BEN)).chairs), ALL_THREE, False, id="a-chair-free"
            ),
            pytest.param(running_hand(), ALL_THREE, False, id="a-hand-runs"),
            pytest.param(replace(passed_in(), dealer=None), ALL_THREE, False, id="never-dealt"),
            pytest.param(ready_at(played_out(), 1, 2, 3), ALL_THREE, True, id="all-three-ready-and-connected"),
            pytest.param(ready_at(played_out(), 1, 2), ALL_THREE, False, id="one-not-ready"),
            pytest.param(played_out(), ALL_THREE, False, id="nobody-ready"),
            pytest.param(ready_at(played_out(), 1, 2, 3), ALL_THREE - {BEN.account_id}, False, id="all-ready-one-away"),
            pytest.param(
                replace(ready_at(played_out(), 1, 3), chairs=ready_at(table_with((1, ANNA), (3, CLEO)), 1, 3).chairs),
                ALL_THREE,
                False,
                id="a-chair-free",
            ),
            pytest.param(at_the_series_end(played_out(), 1, 2, 3), ALL_THREE, True, id="a-played-last-game-all-tapped"),
            pytest.param(
                at_the_series_end(passed_in(), 1, 2, 3), ALL_THREE, True, id="a-passed-in-last-game-all-tapped"
            ),
            pytest.param(at_the_series_end(played_out(), 1, 2), ALL_THREE, False, id="a-played-last-game-two-tapped"),
            pytest.param(at_the_series_end(passed_in(), 1, 2), ALL_THREE, False, id="a-passed-in-last-game-two-tapped"),
            pytest.param(at_the_series_end(passed_in()), ALL_THREE, False, id="a-passed-in-last-game-nobody-tapped"),
            pytest.param(
                at_the_series_end(played_out(), 1, 2, 3), ALL_THREE - {BEN.account_id}, False, id="all-tapped-one-away"
            ),
        ],
    )
    def test_is_due_only_when_no_hand_runs_a_dealer_exists_a_result_is_marked_by_all_three_and_all_three_are_connected(
        self, table, connected, due
    ):
        assert next_deal_due(table, connected) is due

    def test_the_next_hand_replaces_the_cards_and_steps_keeps_the_chairs_and_bumps_the_version_once(self):
        table = passed_in()

        next_hand = dealt_next(table, DRAWN)

        assert (next_hand.dealer, next_hand.hand, next_hand.progress) == (DRAWN.dealer, DRAWN.hand, HandProgress())
        assert next_hand.chairs == table.chairs
        assert next_hand.version == table.version + 1

    def test_the_next_hand_keeps_the_game_list(self):
        table = replace(passed_in(), game_list=(an_entry(),))

        assert dealt_next(table, DRAWN).game_list == table.game_list


class TestNextDealAfterAResult:
    def test_a_passed_in_hand_needs_no_mark(self):
        assert next_deal_due(replace(passed_in(), game_list=(an_entry(),)), ALL_THREE) is True

    def test_the_next_hand_clears_every_mark(self):
        assert ready_seats(dealt_next(ready_at(played_out(), 1, 2, 3), DRAWN)) == []

    def test_the_sit_that_deals_clears_every_mark(self):
        table = ready_at(table_with((1, ANNA), (2, BEN)), 1, 2)

        decision = decide_sit(table, CLEO, 3, DRAWN, SAT_AT)

        assert decision.table.hand == DRAWN.hand
        assert ready_seats(decision.table) == []


def a_free_chair_during_a_result(*ready: int) -> TableRecord:
    return replace(played_out(), chairs=ready_at(table_with((1, ANNA), (2, BEN)), *ready).chairs)


class TestSitDuringAResult:
    def test_no_sit_deals_while_a_result_is_pending(self):
        assert sit_deals(a_free_chair_during_a_result()) is False

    def test_the_sitter_counts_as_ready_and_the_others_keep_their_marks(self):
        decision = decide_sit(a_free_chair_during_a_result(1), DORA, 3, None, SAT_AT)

        assert decision.refusal is None
        assert (decision.table.hand, ready_seats(decision.table)) == (None, [1, 3])
        assert decision.table.version == played_out().version + 1

    def test_a_sit_outside_a_result_sets_no_mark(self):
        decision = decide_sit(table_with((1, ANNA)), BEN, 2, None, SAT_AT)

        assert ready_seats(decision.table) == []


class TestLeavingClearsOnlyTheOwnMark:
    def test_standing_up_frees_the_chair_and_its_mark_and_keeps_the_others(self):
        decision = decide_stand(ready_at(played_out(), 1, 2, 3), ANNA)

        assert occupants_of(decision.table)[0] is None
        assert ready_seats(decision.table) == [2, 3]

    def test_the_server_freeing_an_away_members_chair_clears_its_mark(self):
        decision = decide_free_chair(ready_at(played_out(), 1, 2), ANNA.account_id)

        assert occupants_of(decision.table)[0] is None
        assert ready_seats(decision.table) == [2]


class TestTheSeriesEnd:
    def test_the_deal_that_follows_empties_the_list_and_counts_one(self):
        table = at_the_series_end(replace(passed_in(), game_list=(an_entry(), an_entry())), 1, 2, 3)

        next_series = dealt_next(table, DRAWN)

        assert (next_series.game_list, next_series.series) == ((), Series(3, 1, number=2))
        assert (next_series.dealer, next_series.hand) == (DRAWN.dealer, DRAWN.hand)

    def test_the_next_series_deals_with_the_settings_saved_for_it_and_forgets_them(self):
        kontra = TableOptions(
            kontra=KontraOptions(KontraSayer.BIDDERS_ONLY, KontraReach.UP_TO_HIRSCH, KontraDeadline.OWN_CARD)
        )
        table = at_the_series_end(replace(passed_in(), game_list=(an_entry(), an_entry())), 1, 2, 3)
        saved = replace(table, series=replace(table.series, next_settings=NextSettings(12, kontra, 1)))

        next_series = dealt_next(saved, DRAWN)

        assert (next_series.series, next_series.options) == (Series(12, 1, number=2), kontra)


class TestTheEarlyEnd:
    def test_an_early_end_is_a_series_end_while_no_hand_runs(self):
        ended = replace(played_out(), series=Series(12, 2, ended_early=True))

        assert series_over(ended) is True
        assert series_over(replace(ended, hand=DRAWN.hand)) is False

    def test_the_next_deal_clears_a_standing_proposal(self):
        table = ready_at(replace(played_out(), series=Series(12, 2, end_proposal=an_end_proposal(1, 2))), 1, 2, 3)

        assert dealt_next(table, DRAWN).series == Series(12, 3)

    def test_the_next_series_deals_with_no_early_end(self):
        table = ready_at(replace(played_out(), series=Series(12, 2, ended_early=True)), 1, 2, 3)

        next_series = dealt_next(table, DRAWN)

        assert (next_series.series, next_series.game_list) == (Series(12, 1, number=2), ())

    @pytest.mark.parametrize(
        ("leaver", "proposal_left"),
        [
            pytest.param(ANNA, None, id="the-proposers-leave-clears-the-proposal"),
            pytest.param(BEN, an_end_proposal(1), id="an-accepters-leave-clears-only-the-acceptance"),
            pytest.param(CLEO, an_end_proposal(1, 2), id="anyone-elses-leave-changes-nothing"),
        ],
    )
    def test_a_chair_change_takes_only_its_holders_part_of_the_proposal(self, leaver, proposal_left):
        table = replace(played_out(), series=Series(12, 2, end_proposal=an_end_proposal(1, 2)))

        decision = decide_free_chair(table, leaver.account_id)

        assert decision.table.series.end_proposal == proposal_left

    def test_a_standing_acceptance_survives_a_sit_in_another_chair(self):
        table = replace(a_free_chair_during_a_result(), series=Series(12, 2, end_proposal=an_end_proposal(1, 2)))

        decision = decide_sit(table, DORA, 3, None, SAT_AT)

        assert decision.table.series.end_proposal == an_end_proposal(1, 2)

    def test_a_sit_after_an_early_end_is_not_ready_and_deals_nothing(self):
        table = replace(a_free_chair_during_a_result(), series=Series(12, 2, ended_early=True))

        decision = decide_sit(table, DORA, 3, DRAWN, SAT_AT)

        assert (sit_deals(table), decision.table.hand, ready_seats(decision.table)) == (False, None, [])


class TestSeries:
    @pytest.mark.parametrize("length", [0, 2, 4, 100, 102])
    def test_refuses_a_length_outside_the_range_or_off_the_step(self, length):
        with pytest.raises(ValueError, match="multiple of"):
            Series(length, 0)

    @pytest.mark.parametrize("deals", [-1, 13])
    def test_refuses_deals_outside_zero_to_its_length(self, deals):
        with pytest.raises(ValueError, match=r"no .* deals"):
            Series(12, deals)

    def test_refuses_a_number_below_one(self):
        with pytest.raises(ValueError, match="numbered from one"):
            Series(3, 1, number=0)

    def test_refuses_settings_for_the_next_series_while_it_is_running(self):
        with pytest.raises(ValueError, match="only a series that is over holds settings"):
            Series(12, 3, next_settings=NextSettings(12, TableOptions(), 0))

    def test_refuses_settings_whose_revision_counts_below_zero(self):
        with pytest.raises(ValueError, match="revision of settings counts saves"):
            NextSettings(12, TableOptions(), -1)

    def test_refuses_a_standing_proposal_beside_a_refusal(self):
        proposal = an_end_proposal(1)
        refused_by = frozenset({2})

        with pytest.raises(ValueError, match="follows no refusal"):
            Series(12, 2, end_proposal=proposal, end_refused_by=refused_by)

    @pytest.mark.parametrize("length", [3, 12, 99])
    def test_takes_each_length_the_rules_name(self, length):
        assert Series(length, length).length == length


@pytest.mark.parametrize(
    ("streams", "leases", "present"),
    [
        (frozenset(), frozenset(), frozenset()),
        (frozenset({BEN.account_id}), frozenset(), frozenset({BEN.account_id})),
        (frozenset(), frozenset({ANNA.account_id}), frozenset({ANNA.account_id})),
        (frozenset(), frozenset({DORA.account_id}), frozenset()),
        (frozenset({DORA.account_id}), frozenset({ANNA.account_id}), frozenset({DORA.account_id, ANNA.account_id})),
        (None, frozenset({ANNA.account_id}), None),
    ],
    ids=["nobody", "a stream", "a lease of an occupant", "a lease of a stranger", "both", "presence cannot tell"],
)
def test_an_occupants_lease_counts_as_present_but_a_strangers_does_not(streams, leases, present):
    table = table_with((1, ANNA), (2, BEN))

    attendance = None if streams is None else Attendance(streams, leases)

    assert present_at(table, attendance) == present


def dealt(table: TableRecord) -> TableRecord:
    return replace(table, dealer=DRAWN.dealer, hand=DRAWN.hand)


@pytest.mark.parametrize(
    ("table", "streaming", "waits"),
    [
        pytest.param(dealt(table_with((1, ANNA), (2, LEO))), frozenset(), True, id="a-person-sits-and-nobody-streams"),
        pytest.param(
            dealt(table_with((1, ANNA), (2, LEO))), frozenset({ANNA.account_id}), False, id="the-seated-person-streams"
        ),
        pytest.param(
            dealt(table_with((1, ANNA), (2, LEO))), frozenset({DORA.account_id}), True, id="only-a-viewer-streams"
        ),
        pytest.param(
            dealt(table_with((1, ANNA), (2, BEN), (3, LEO))),
            frozenset({BEN.account_id}),
            False,
            id="one-of-two-seated-people-streams",
        ),
        pytest.param(dealt(table_with((1, LEO), (2, MIA))), frozenset(), True, id="the-last-person-stood-up"),
        pytest.param(
            dealt(table_with((1, LEO), (2, MIA), (3, replace(LEO, account_id="account-leo-two")))),
            frozenset(),
            False,
            id="every-chair-is-an-agents",
        ),
        pytest.param(table_with((1, ANNA), (2, LEO)), frozenset(), False, id="no-hand-was-dealt"),
    ],
)
def test_a_dealt_table_waits_for_a_person_while_no_seated_person_streams_and_a_chair_is_not_an_agents(
    table, streaming, waits
):
    assert waits_for_a_person(table, streaming) is waits


SOMEONE = frozenset({"account-anna"})


@pytest.mark.parametrize(
    ("connected", "wait", "dealt", "step"),
    [
        pytest.param(None, EmptyWait.UNSET, False, PresenceStep.KEEP, id="presence-stopped-without-a-time"),
        pytest.param(None, EmptyWait.UP, False, PresenceStep.KEEP, id="presence-stopped-with-a-time-up"),
        pytest.param(frozenset(), EmptyWait.UNSET, False, PresenceStep.STAMP, id="empty-without-a-time"),
        pytest.param(frozenset(), EmptyWait.RUNNING, False, PresenceStep.KEEP, id="empty-keeps-an-earlier-time"),
        pytest.param(frozenset(), EmptyWait.UNSET, True, PresenceStep.KEEP, id="empty-after-a-hand-was-dealt"),
        pytest.param(SOMEONE, EmptyWait.UNSET, False, PresenceStep.KEEP, id="someone-without-a-time"),
        pytest.param(
            SOMEONE,
            EmptyWait.RUNNING,
            False,
            PresenceStep.CLEAR,
            id="someone-before-the-wait-is-up",
        ),
        pytest.param(SOMEONE, EmptyWait.UP, False, PresenceStep.END, id="someone-when-the-wait-is-up"),
        pytest.param(SOMEONE, EmptyWait.UP, True, PresenceStep.CLEAR, id="someone-at-a-dealt-table"),
    ],
)
def test_who_is_present_decides_what_happens_to_the_time_since_when_nobody_was(connected, wait, dealt, step):
    table = replace(table_with((1, ANNA)), dealer=1 if dealt else None)

    assert presence_step(table, connected, wait) is step


@pytest.mark.parametrize(
    ("connected", "wait", "dealt", "step"),
    [
        pytest.param(None, EmptyWait.UP, False, PresenceStep.KEEP, id="presence-stopped"),
        pytest.param(frozenset(), EmptyWait.UNSET, False, PresenceStep.KEEP, id="no-time-is-set"),
        pytest.param(frozenset(), EmptyWait.RUNNING, False, PresenceStep.KEEP, id="empty-before-the-wait-is-up"),
        pytest.param(frozenset(), EmptyWait.UP, False, PresenceStep.END, id="empty-when-the-wait-is-up"),
        pytest.param(frozenset(), EmptyWait.UP, True, PresenceStep.KEEP, id="empty-after-a-hand-was-dealt"),
        pytest.param(SOMEONE, EmptyWait.UP, False, PresenceStep.CLEAR, id="someone-never-ends-it"),
        pytest.param(SOMEONE, EmptyWait.RUNNING, False, PresenceStep.CLEAR, id="someone-clears-it"),
        pytest.param(SOMEONE, EmptyWait.UNSET, False, PresenceStep.KEEP, id="someone-without-a-time"),
    ],
)
def test_a_sweep_ends_only_an_empty_table_and_clears_the_time_of_an_occupied_one(connected, wait, dealt, step):
    table = replace(table_with((1, ANNA)), dealer=1 if dealt else None)

    assert empty_step(table, connected, wait) is step
