"""A table is a member place: an agent is a member exactly while it holds a chair or an invitation to it is open."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta

import pytest
from agents.calling import CallOutcome, ControlOutcome, ControlRowState, ControlView, InviteRefusal, OfferState
from agents.member import INVITATION_SECONDS, AcceptInvitationRefusal, Invitation

from skat.table.member_place import ENDED_CALL_KEPT, Acceptance, CallOffer, EndedRow, SeatedOffer
from skat.table.records import (
    CreateTable,
    EndedTable,
    HandProgress,
    OccupantKind,
    SeatHeld,
    Series,
    TableId,
)
from skat.table.rules import decide_free_chair
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.calls import call_facts, viewer_of
from tests.support.faulty_tables import FaultyTableTransactions
from tests.support.member_place_scene import (
    BACH,
    CLEO,
    MOZART,
    NOBODY,
    OPENER,
    OWNER,
    START,
    UNKNOWN_TABLE,
    VISITOR,
    Scene,
    active_standing,
    invited_standing,
)
from tests.support.open_chairs import PHASES, REARHAND_SEAT, sent_away
from tests.support.played_game import after_the_first_game
from tests.support.seated_tables import ANOTHER_OWNERS_GROUPS


@pytest.fixture
def scene():
    return Scene()


class TestInviteAnAgent:
    def test_an_invitation_shows_in_the_agents_standing_with_its_id_epoch_and_expiry(self, scene):
        offer = scene.invite()

        assert isinstance(offer, Invitation)
        assert (offer.epoch, offer.expires_at) == (0, START + timedelta(seconds=INVITATION_SECONDS))
        assert scene.standing() == (invited_standing(scene, offer),)

    def test_no_other_agent_stands_at_the_table(self, scene):
        scene.invite()

        assert scene.standing(BACH) == ()

    @pytest.mark.parametrize(
        ("arrange", "refusal"),
        [
            pytest.param(
                lambda scene: scene.invite(inviter=VISITOR.account_id),
                InviteRefusal.INVITED_BY_ANOTHER,
                id="someone-else-invited-it",
            ),
            pytest.param(lambda scene: scene.sit(MOZART, 2), InviteRefusal.ALREADY_THERE, id="the-agent-holds-a-chair"),
        ],
    )
    def test_is_refused_and_writes_nothing_when_the_agent_is_invited_by_someone_else_or_seated(
        self, scene, arrange, refusal
    ):
        arrange(scene)
        before = scene.snapshot()

        assert scene.invite() is refusal
        assert scene.snapshot() == before

    @pytest.mark.parametrize(
        ("facts", "refusal"),
        [
            ({"viewer_present": False}, InviteRefusal.NOT_PRESENT),
            (
                {"viewer_account": "account-someone-else", "viewer_groups": ANOTHER_OWNERS_GROUPS},
                InviteRefusal.NOT_A_MEMBER,
            ),
            ({"agent_listens": False}, InviteRefusal.NOT_LISTENING),
            ({"owner_present": False}, InviteRefusal.OWNER_ABSENT),
        ],
    )
    def test_is_refused_and_writes_nothing_when_a_fact_of_the_call_is_against_it(self, scene, facts, refusal):
        before = scene.snapshot()

        assert scene.invite(**facts) is refusal
        assert scene.snapshot() == before

    def test_is_refused_and_writes_nothing_when_no_chair_is_free(self, scene):
        scene.sit(VISITOR, 2)
        scene.sit(CLEO, 3)
        before = scene.snapshot()

        assert scene.invite() is InviteRefusal.NO_FREE_SEAT
        assert scene.snapshot() == before

    def test_the_expiry_is_the_duration_after_the_services_own_clock(self, scene):
        scene.at(START + timedelta(minutes=7))

        offer = scene.invite()

        assert offer.expires_at == START + timedelta(minutes=7, seconds=INVITATION_SECONDS)

    def test_the_inviter_who_asks_again_gets_the_open_invitation_and_nothing_is_written_or_told(self, scene):
        first = scene.invite()
        before = scene.snapshot()
        scene.signals.clear()

        again = scene.invite()

        assert again == first
        assert scene.snapshot() == before
        assert scene.signals == []

    @pytest.mark.parametrize("table_id", [UNKNOWN_TABLE, "not-a-table"])
    def test_is_refused_for_a_table_that_is_not_live(self, scene, table_id):
        assert scene.invite(table_id=table_id) is None
        assert scene.book() is None

    def test_is_refused_for_a_table_that_ended(self, scene):
        scene.service.server_steps().end_empty_table(TableId(scene.table_id), nullcontext(streaming()), 0)

        assert scene.invite() is None

    def test_an_invitation_that_ran_out_is_replaced_by_a_new_one(self, scene):
        first = scene.invite()
        scene.at(START + timedelta(seconds=INVITATION_SECONDS))

        second = scene.invite()

        assert isinstance(second, Invitation)
        assert second.id != first.id
        assert scene.standing() == (invited_standing(scene, second),)


class TestOffersAtATable:
    def offers(self, scene, *agents, table_id=None, **facts):
        calls = [call_facts(agent.account_id, OWNER, **facts) for agent in agents]
        viewer = viewer_of(call_facts(OWNER, OWNER, **facts))
        return scene.service.offers_at(TableId(table_id or scene.table_id), calls, streaming(), **viewer)

    def test_each_agent_has_its_own_offer_from_one_read(self, scene):
        scene.invite(MOZART)

        offers = self.offers(scene, MOZART, BACH)

        assert offers.listed == (
            CallOffer(OfferState.INVITING, INVITATION_SECONDS, row=ControlRowState.INVITING),
            CallOffer(OfferState.AVAILABLE, row=ControlRowState.AVAILABLE),
        )

    def test_an_inviting_row_counts_down_on_the_services_clock(self, scene):
        scene.invite(MOZART)
        scene.at(START + timedelta(seconds=INVITATION_SECONDS - 30))

        assert self.offers(scene, MOZART).listed == (CallOffer(OfferState.INVITING, 30, row=ControlRowState.INVITING),)

    def test_an_invitation_that_ran_out_is_available_again_with_its_outcome_and_the_read_forgets_nothing(self, scene):
        scene.invite(MOZART)
        scene.at(START + timedelta(seconds=INVITATION_SECONDS))
        before = scene.snapshot()

        assert self.offers(scene, MOZART).listed == (
            CallOffer(OfferState.AVAILABLE, row=EndedRow(ControlOutcome.NO_ANSWER, calls_again=True)),
        )
        assert scene.snapshot() == before

    @pytest.mark.parametrize("table_id", [UNKNOWN_TABLE, "not-a-table"])
    def test_a_table_that_is_not_live_has_no_offers(self, scene, table_id):
        assert self.offers(scene, MOZART, table_id=table_id) is None

    def test_a_table_that_ended_has_no_offers_and_answers_what_stays_of_it(self, scene):
        scene.service.server_steps().end_empty_table(TableId(scene.table_id), nullcontext(streaming()), 0)

        ended = self.offers(scene, MOZART)

        assert isinstance(ended, EndedTable)
        assert ended.id == TableId(scene.table_id)

    def test_a_seated_agent_the_calls_do_not_name_is_answered_with_its_chairs_name_and_a_here_offer(self, scene):
        scene.sit(MOZART, 2)

        offers = self.offers(scene, BACH)

        assert offers.seated == (
            SeatedOffer(MOZART.account_id, "Mozart", CallOffer(OfferState.HERE, row=ControlRowState.HERE)),
        )

    def test_a_seated_agent_the_calls_name_is_not_answered_twice(self, scene):
        scene.sit(MOZART, 2)

        offers = self.offers(scene, MOZART)

        assert (offers.listed, offers.seated) == ((CallOffer(OfferState.HERE, row=ControlRowState.HERE),), ())

    def test_a_person_seated_at_the_table_is_no_seated_agent(self, scene):
        scene.sit(VISITOR, 2)

        assert self.offers(scene).seated == ()


class TestTheControlOfATable:
    def offers(self, scene, *agents):
        calls = [call_facts(agent.account_id, OWNER) for agent in agents]
        return scene.service.offers_at(
            TableId(scene.table_id), calls, streaming(), **viewer_of(call_facts(OWNER, OWNER))
        )

    @pytest.mark.parametrize("agents", [(), (MOZART,), (MOZART, BACH)], ids=["no-call", "one-call", "two-calls"])
    def test_is_full_exactly_when_no_chair_is_free_whoever_is_offered(self, scene, agents):
        scene.sit(VISITOR, 2)
        scene.sit(CLEO, 3)

        assert self.offers(scene, *agents).control == ControlView(shown=True, full=True)

    def test_is_not_full_while_a_chair_is_free(self, scene):
        assert self.offers(scene, MOZART).control == ControlView(shown=True, full=False)

    def test_is_not_full_while_a_chair_is_free_though_an_agent_that_left_a_taken_chair_is_refused_for_room(self, scene):
        table = sent_away(PHASES["auction"](), REARHAND_SEAT)
        held = SeatHeld(MOZART.account_id, 1)
        scene.store.tables[scene.table_id] = replace(
            table, id=TableId(scene.table_id), progress=replace(table.progress, seats_held=frozenset({held}))
        )

        offers = self.offers(scene, MOZART)

        assert (offers.listed, offers.control) == (
            (CallOffer(InviteRefusal.NO_FREE_SEAT),),
            ControlView(shown=True, full=False),
        )


class TestAnAcceptSeatsTheAgent:
    def test_the_agent_holds_the_lowest_free_chair_at_once_and_the_invitation_is_gone(self, scene):
        scene.sit(VISITOR, 2)
        offer = scene.invite()

        result = scene.accept(offer)

        assert result.refusal is None
        assert scene.occupants() == ["Anna", "Ben", "Mozart"]
        assert scene.standing() == (active_standing(scene),)

    def test_the_chair_reads_agent_and_the_table_version_rises_as_for_a_sit(self, scene):
        offer = scene.invite()
        version = scene.table.version

        scene.accept(offer)

        chair = scene.table.chairs[1]
        assert (chair.occupant.display_name, chair.occupant.kind) == ("Mozart", OccupantKind.AGENT)
        assert scene.table.version == version + 1

    def test_takes_the_first_chair_when_the_opener_stood_up_from_it(self, scene):
        scene.sit(VISITOR, 3)
        scene.stand(OPENER)
        offer = scene.invite()

        scene.accept(offer, connected=frozenset({OWNER}))

        assert scene.occupants() == ["Mozart", None, "Ben"]

    def test_an_owner_who_only_watches_the_open_table_is_present(self, scene):
        scene.stand(OPENER)
        offer = scene.invite()

        result = scene.accept(offer, connected=frozenset({OWNER}))

        assert result.refusal is None

    def test_an_agent_that_sits_at_another_table_is_seated_here_too(self, scene):
        other = scene.service.create(MOZART, CreateTable(command_id="command-mozart")).id
        offer = scene.invite()

        scene.accept(offer)

        held = {standing.place.id for standing in scene.standing()}
        assert held == {other, scene.table_id}

    def test_the_invitation_ends_and_keeps_neither_person(self, scene):
        offer = scene.invite()

        scene.accept(offer)

        entry = scene.book()
        assert (entry.epoch, entry.invitation) == (0, None)

    def test_the_agent_stays_a_member_when_its_owner_leaves_afterwards(self, scene):
        offer = scene.invite()
        scene.accept(offer)

        scene.stand(OPENER)

        assert scene.standing() == (active_standing(scene),)

    def test_a_retry_of_the_accept_is_stale(self, scene):
        offer = scene.invite()
        scene.accept(offer)

        assert scene.accept(offer).refusal is AcceptInvitationRefusal.STALE_INVITATION


class TestTheAcceptThatFillsTheThirdChair:
    @pytest.fixture
    def offer(self, scene):
        scene.sit(VISITOR, 2)
        return scene.invite()

    def test_deals_the_hand_as_a_sit_does_with_its_last_played_time(self, scene, offer):
        scene.at(START + timedelta(seconds=60))

        scene.accept(offer, connected=frozenset({OWNER}))

        assert scene.table.hand is not None
        assert scene.store.last_played_at[scene.table_id] == START + timedelta(seconds=60)
        assert scene.store.empty_since_by_table[scene.table_id] is None

    def test_deals_nothing_while_a_chair_stays_free(self, scene):
        offer = scene.invite()

        scene.accept(offer)

        assert (scene.table.hand, scene.table_id in scene.store.last_played_at) == (None, False)

    def test_counts_the_agent_as_ready_while_a_games_result_is_pending(self, scene, offer):
        scene.sit(CLEO, 3)
        scene.store.tables[scene.table_id] = after_the_first_game(scene.table)
        scene.store.tables[scene.table_id] = decide_free_chair(scene.table, CLEO.account_id).table

        result = scene.accept(offer)

        assert result.result_pending is True
        assert [(chair.occupant.display_name, chair.ready) for chair in scene.table.chairs] == [
            ("Anna", False),
            ("Ben", False),
            ("Mozart", True),
        ]
        assert scene.table.hand is None

    def test_deals_nothing_and_marks_nobody_at_a_series_end(self, scene, offer):
        scene.sit(CLEO, 3)
        scene.store.tables[scene.table_id] = after_the_first_game(scene.table)
        scene.store.tables[scene.table_id] = decide_free_chair(scene.table, CLEO.account_id).table
        scene.store.tables[scene.table_id] = replace(scene.table, series=Series(3, 3))

        scene.accept(offer)

        assert (scene.table.hand, [chair.ready for chair in scene.table.chairs]) == (None, [False, False, False])


class TestTheAcceptDuringARunningHand:
    @pytest.fixture
    def left_chair_two(self, scene):
        """The agent held chair 2 of the hand Anna (1) and Ben (3) played with it, and stood up from it."""
        scene.sit(VISITOR, 3)
        scene.sit(MOZART, 2)
        scene.stand(MOZART)
        return scene

    def test_the_agent_sits_in_the_chair_it_held_when_it_is_free_though_a_lower_chair_is_free_too(self, left_chair_two):
        scene = left_chair_two
        scene.stand(OPENER)
        offer = scene.invite()

        result = scene.accept(offer)

        assert result.refusal is None
        assert scene.occupants() == [None, "Mozart", "Ben"]

    def test_the_agent_is_busy_when_the_chair_it_held_is_taken_though_another_is_free(self, left_chair_two):
        scene = left_chair_two
        offer = scene.invite()
        scene.sit(CLEO, 2)
        scene.stand(OPENER)
        before = scene.table

        result = scene.accept(offer)

        assert result.refusal is AcceptInvitationRefusal.BUSY
        assert (scene.table, scene.standing(), scene.book().ended_call.outcome) == (before, (), CallOutcome.BUSY)

    def test_an_agent_that_held_no_chair_of_the_hand_takes_the_lowest_free_chair(self, scene):
        scene.sit(VISITOR, 2)
        scene.sit(CLEO, 3)
        scene.stand(OPENER)
        scene.stand(VISITOR)
        offer = scene.invite()

        scene.accept(offer)

        assert scene.occupants() == ["Mozart", None, "Cleo"]

    def test_the_agent_takes_any_free_chair_once_the_hand_is_over(self, left_chair_two):
        scene = left_chair_two
        scene.store.tables[scene.table_id] = replace(scene.table, hand=None, progress=HandProgress())
        scene.stand(OPENER)
        offer = scene.invite()

        scene.accept(offer)

        assert scene.occupants() == ["Mozart", None, "Ben"]


class TestStaleInvitation:
    """Nothing changes: not the table, not the book, and an open invitation stays open."""

    @pytest.mark.parametrize(
        "changes",
        [
            pytest.param({"invitation_id": "another-id"}, id="another-id"),
            pytest.param({"epoch": 1}, id="another-epoch"),
            pytest.param({"table_id": UNKNOWN_TABLE}, id="a-table-that-does-not-exist"),
            pytest.param({"table_id": "not-a-table"}, id="a-table-id-that-is-no-id"),
        ],
    )
    def test_when_the_arguments_do_not_name_the_open_invitation(self, scene, changes):
        offer = scene.invite()
        before = scene.snapshot()

        result = scene.accept(offer, **changes)

        assert result.refusal is AcceptInvitationRefusal.STALE_INVITATION
        assert scene.snapshot() == before
        assert scene.standing() == (invited_standing(scene, offer),)

    def test_when_the_invitation_ran_out_on_the_services_clock(self, scene):
        offer = scene.invite()
        scene.at(START + timedelta(seconds=INVITATION_SECONDS))
        before = scene.snapshot()

        assert scene.accept(offer).refusal is AcceptInvitationRefusal.STALE_INVITATION
        assert scene.snapshot() == before

    def test_when_the_table_ended(self, scene):
        offer = scene.invite()
        scene.service.server_steps().end_empty_table(TableId(scene.table_id), nullcontext(streaming()), 0)

        assert scene.accept(offer).refusal is AcceptInvitationRefusal.STALE_INVITATION

    def test_when_another_agent_accepts(self, scene):
        offer = scene.invite()
        before = scene.snapshot()

        result = scene.accept(offer, agent=BACH)

        assert result.refusal is AcceptInvitationRefusal.STALE_INVITATION
        assert scene.snapshot() == before

    @pytest.mark.parametrize("owner", [None, "account-someone-else"], ids=["a-token-without-an-owner", "another-owner"])
    def test_when_the_owner_of_the_token_is_not_the_owner_of_the_invitation(self, scene, owner):
        offer = scene.invite()
        before = scene.snapshot()

        assert scene.accept(offer, owner=owner).refusal is AcceptInvitationRefusal.STALE_INVITATION
        assert scene.snapshot() == before

    def test_when_the_agent_sat_down_by_the_tables_link_first(self, scene):
        offer = scene.invite()
        scene.sit(MOZART, 3)
        before = scene.snapshot()

        assert scene.accept(offer).refusal is AcceptInvitationRefusal.STALE_INVITATION
        assert scene.snapshot() == before
        assert scene.standing() == (active_standing(scene),)

    def test_is_answered_before_the_owner_is_checked(self, scene):
        offer = scene.invite()

        result = scene.accept(offer, connected=NOBODY, invitation_id="another-id")

        assert result.refusal is AcceptInvitationRefusal.STALE_INVITATION
        assert scene.standing() == (invited_standing(scene, offer),)


class TestAnEndedCallIsKeptWhileItIsTold:
    @pytest.mark.parametrize(
        ("full", "connected", "owner_present", "outcome", "answer"),
        [
            pytest.param(
                False, NOBODY, False, ControlOutcome.OWNER_ABSENT, InviteRefusal.OWNER_ABSENT, id="the-owner-was-away"
            ),
            pytest.param(
                True, frozenset({OWNER}), True, ControlOutcome.BUSY, InviteRefusal.NO_FREE_SEAT, id="no-chair-was-free"
            ),
        ],
    )
    def test_a_read_inside_the_kept_time_changes_nothing_and_still_tells_the_outcome(
        self, scene, full, connected, owner_present, outcome, answer
    ):
        offer = scene.invite()
        if full:
            scene.sit(VISITOR, 2)
            scene.sit(CLEO, 3)
        scene.accept(offer, connected=connected)
        kept = scene.book()
        scene.at(START + ENDED_CALL_KEPT - timedelta(seconds=1))

        assert scene.standing() == ()
        assert scene.book() == kept
        assert scene.offers_to_the_caller(owner_present=owner_present) == CallOffer(
            answer, row=EndedRow(outcome, calls_again=False)
        )

    def test_a_read_once_the_kept_time_has_passed_forgets_it(self, scene):
        scene.accept(scene.invite(), connected=NOBODY)
        scene.at(START + ENDED_CALL_KEPT)

        assert scene.standing() == ()
        assert (scene.book().invitation, scene.book().ended_call) == (None, None)


class TestSponsorAway:
    @pytest.mark.parametrize(
        "connected",
        [NOBODY, frozenset({VISITOR.account_id})],
        ids=["nobody-is-at-the-table", "only-another-person-is"],
    )
    def test_when_the_owner_has_no_stream_on_the_table_and_the_invitation_ends(self, scene, connected):
        offer = scene.invite()
        before = scene.table

        result = scene.accept(offer, connected=connected)

        assert result.refusal is AcceptInvitationRefusal.SPONSOR_AWAY
        assert scene.table == before
        assert scene.standing() == ()
        assert scene.book().ended_call.outcome is CallOutcome.OWNER_AWAY
        assert scene.offers_to_the_caller(owner_present=False) == CallOffer(
            InviteRefusal.OWNER_ABSENT, row=EndedRow(ControlOutcome.OWNER_ABSENT, calls_again=False)
        )

    def test_when_the_owner_is_seated_but_away(self, scene):
        offer = scene.invite()

        result = scene.accept(offer, connected=NOBODY)

        assert scene.table.chairs[0].occupant.account_id == OWNER
        assert result.refusal is AcceptInvitationRefusal.SPONSOR_AWAY

    def test_is_answered_before_the_table_is_found_full(self, scene):
        offer = scene.invite()
        scene.sit(VISITOR, 2)
        scene.sit(CLEO, 3)

        assert scene.accept(offer, connected=NOBODY).refusal is AcceptInvitationRefusal.SPONSOR_AWAY


class TestBusy:
    def test_when_no_chair_is_free_and_the_invitation_ends(self, scene):
        offer = scene.invite()
        scene.sit(VISITOR, 2)
        scene.sit(CLEO, 3)
        before = scene.table

        result = scene.accept(offer)

        assert result.refusal is AcceptInvitationRefusal.BUSY
        assert scene.table == before
        assert scene.standing() == ()
        assert scene.book().ended_call.outcome is CallOutcome.BUSY
        assert scene.offers_to_the_caller() == CallOffer(
            InviteRefusal.NO_FREE_SEAT, row=EndedRow(ControlOutcome.BUSY, calls_again=False)
        )

    def test_a_new_invitation_to_the_same_agent_works_after_a_refusal(self, scene):
        offer = scene.invite()
        scene.accept(offer, connected=NOBODY)

        assert isinstance(scene.invite(), Invitation)


class TestAnExpiredInvitation:
    def test_is_absent_at_the_next_read_and_the_caller_is_told_it_ran_out_unanswered(self, scene):
        scene.invite()
        scene.at(START + timedelta(seconds=INVITATION_SECONDS))

        assert scene.standing() == ()
        assert scene.offers_to_the_caller() == CallOffer(
            OfferState.AVAILABLE, row=EndedRow(ControlOutcome.NO_ANSWER, calls_again=True)
        )

    def test_is_forgotten_with_its_two_people_by_the_read_after_the_outcome_is_kept(self, scene):
        scene.invite()
        scene.at(START + timedelta(seconds=INVITATION_SECONDS) + ENDED_CALL_KEPT)

        assert scene.standing() == ()
        assert (scene.book().invitation, scene.book().ended_call) == (None, None)

    def test_an_invite_to_the_pair_clears_the_ids_of_the_old_one_by_replacing_them(self, scene):
        scene.invite(inviter="account-first")
        scene.at(START + timedelta(seconds=INVITATION_SECONDS))

        scene.invite(inviter="account-second")

        assert scene.book().invitation.inviter_account == "account-second"

    def test_signals_nothing(self, scene):
        scene.invite()
        scene.signals.clear()

        scene.at(START + timedelta(seconds=INVITATION_SECONDS))

        assert scene.signals == []


class TestSignals:
    """Every written change of an agent's standing is signalled after its commit, to the agents it concerns."""

    def test_an_invitation_signals_the_agent_who_then_reads_it(self, scene):
        offer = scene.invite()

        assert scene.signals == [(frozenset({MOZART.account_id}), (invited_standing(scene, offer),))]

    def test_an_accept_signals_the_agent_who_then_reads_the_table_active(self, scene):
        offer = scene.invite()
        scene.signals.clear()

        scene.accept(offer)

        assert scene.signals == [(frozenset({MOZART.account_id}), (active_standing(scene),))]

    @pytest.mark.parametrize(
        "refuse",
        [
            pytest.param(lambda scene, offer: scene.accept(offer, connected=NOBODY), id="sponsor-away"),
            pytest.param(lambda scene, offer: scene.accept(offer, owner=None), id="stale"),
        ],
    )
    def test_a_refusal_signals_only_when_it_ended_the_invitation(self, scene, refuse):
        offer = scene.invite()
        scene.signals.clear()

        result = refuse(scene, offer)

        ended = result.refusal is AcceptInvitationRefusal.SPONSOR_AWAY
        assert [accounts for accounts, _ in scene.signals] == ([frozenset({MOZART.account_id})] if ended else [])

    def test_an_agents_sit_stand_and_opening_signal_it_and_a_persons_signal_nobody(self, scene):
        scene.sit(VISITOR, 2)
        scene.stand(VISITOR)
        assert scene.signals == []

        scene.sit(MOZART, 2)
        scene.stand(MOZART)
        scene.service.create(MOZART, CreateTable(command_id="command-mozart"))

        assert [accounts for accounts, _ in scene.signals] == [frozenset({MOZART.account_id})] * 3

    def test_the_holds_freeing_signals_the_agent_who_then_reads_it_absent(self, scene):
        scene.sit(MOZART, 2)
        scene.signals.clear()

        scene.store.hold_due(scene.table_id, MOZART.account_id)
        scene.service.server_steps().free_held_chair(TableId(scene.table_id), MOZART.account_id, nullcontext(True))

        assert scene.signals == [(frozenset({MOZART.account_id}), ())]

    def test_the_end_of_the_table_signals_every_agent_that_sat_or_was_invited_there(self, scene):
        scene.invite(BACH)
        scene.sit(MOZART, 2)
        scene.stand(OPENER)
        scene.signals.clear()

        scene.service.server_steps().end_empty_table(TableId(scene.table_id), nullcontext(streaming()), 0)

        assert scene.signals == [(frozenset({MOZART.account_id, BACH.account_id}), ())]

    def test_the_end_of_a_table_a_late_arrival_finds_up_signals_them_too(self, scene):
        scene.invite(BACH)
        scene.stand(OPENER)
        scene.at(START + timedelta(seconds=120))
        scene.service.server_steps().note_presence(TableId(scene.table_id), nullcontext(streaming()), 60)
        scene.at(START + timedelta(seconds=240))
        scene.signals.clear()

        arrival = nullcontext(streaming({VISITOR.account_id}))
        assert scene.service.server_steps().note_presence(TableId(scene.table_id), arrival, 60) is True

        assert [accounts for accounts, _ in scene.signals] == [frozenset({BACH.account_id})]

    def test_a_command_that_changes_no_chair_signals_nobody(self, scene):
        scene.sit(VISITOR, 2)
        scene.sit(CLEO, 3)
        scene.signals.clear()

        scene.service.server_steps().note_presence(
            TableId(scene.table_id), nullcontext(streaming(frozenset({VISITOR.account_id}))), 60
        )

        assert scene.signals == []

    def test_nothing_is_signalled_when_the_transaction_fails(self, scene):
        offer = scene.invite()
        scene.signals.clear()
        failing = TableService(
            FaultyTableTransactions(scene.store, save_failure=ConnectionError("lost")), now=lambda: scene.now
        )
        failing = failing.with_standing_signal(scene.signals.append)
        arguments = Acceptance(scene.table_id, offer.id, offer.epoch)
        owner_present = frozenset({OWNER})

        with pytest.raises(ConnectionError):
            failing.accept_invitation(MOZART, OWNER, arguments, streaming(owner_present))

        assert scene.signals == []
