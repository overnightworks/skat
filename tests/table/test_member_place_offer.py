"""Who may call whom is one decision: the row a person sees and the outcome of the call are the same function."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from agents.calling import CallOutcome, ControlOutcome, ControlRowState, EndedCall, InviteRefusal, OfferState
from agents.member import INVITATION_SECONDS
from agents.sharing import Admission

from skat.table.member_place import (
    ENDED_CALL_KEPT,
    BookEntry,
    CallOffer,
    EndedRow,
    InvitationId,
    OpenInvitation,
    decide_invite,
    table_offers_of,
)
from skat.table.records import HandProgress, SeatHeld
from tests.support.calls import call_facts, call_offer_of
from tests.support.open_chairs import PHASES, REARHAND_SEAT, sent_away
from tests.support.played_game import after_the_first_game, table_in, with_agents
from tests.support.seated_tables import ANOTHER_OWNERS_GROUPS

NOW = datetime(2026, 11, 12, 9, tzinfo=UTC)
LASTING = timedelta(seconds=INVITATION_SECONDS)
VIEWER = "account-viewer"
OWNER = "account-owner"
AGENT = "account-agent"
OTHER_PERSON = "account-someone-else"


def entry_inviting(inviter, *, expires_at=NOW + LASTING, epoch=0):
    table = table_in(HandProgress())
    return BookEntry(table.id, AGENT, epoch, OpenInvitation("invitation-1", expires_at, OWNER, inviter))


def entry_ended(inviter, outcome, *, at=NOW, epoch=0):
    table = table_in(HandProgress())
    return BookEntry(table.id, AGENT, epoch, ended_call=EndedCall(inviter=inviter, outcome=outcome, at=at))


def a_table_with_a_free_chair():
    return sent_away(table_in(HandProgress()), REARHAND_SEAT)


def facts(**changes):
    return call_facts(AGENT, OWNER, VIEWER, **changes)


def seated_agent(table):
    return table.chairs[0].occupant.account_id


def seated_facts(table):
    return call_facts(seated_agent(table), OWNER, VIEWER)


def a_table_with_the_owners_agent():
    return with_agents(a_table_with_a_free_chair(), 1, owner_account=OWNER)


class TestWhatACallComesTo:
    def test_a_member_present_calls_a_listening_agent_whose_owner_is_present_to_a_table_with_a_free_chair(self):
        assert call_offer_of(facts(), a_table_with_a_free_chair(), None, NOW).answer is OfferState.AVAILABLE

    @pytest.mark.parametrize(
        ("changes", "refusal"),
        [
            pytest.param({"viewer_present": False}, InviteRefusal.NOT_PRESENT, id="the-viewer-is-not-at-the-table"),
            pytest.param(
                {"viewer_groups": ANOTHER_OWNERS_GROUPS}, InviteRefusal.NOT_A_MEMBER, id="another-owners-group"
            ),
            pytest.param({"agent_listens": False}, InviteRefusal.NOT_LISTENING, id="the-agent-does-not-listen"),
            pytest.param({"owner_present": False}, InviteRefusal.OWNER_ABSENT, id="the-owner-is-away"),
        ],
    )
    def test_a_fact_against_the_call_refuses_it_with_its_reason(self, changes, refusal):
        assert call_offer_of(facts(**changes), a_table_with_a_free_chair(), None, NOW).answer is refusal

    def test_a_table_without_a_free_chair_has_no_room(self):
        assert call_offer_of(facts(), table_in(HandProgress()), None, NOW).answer is InviteRefusal.NO_FREE_SEAT

    @pytest.mark.parametrize("phase", PHASES)
    def test_the_chair_a_running_hand_waits_for_counts_as_free_in_every_phase(self, phase):
        table = sent_away(PHASES[phase](), REARHAND_SEAT)

        assert call_offer_of(facts(), table, None, NOW).answer is OfferState.AVAILABLE

    @pytest.mark.parametrize(
        ("held_seat", "offer"),
        [
            pytest.param(1, InviteRefusal.NO_FREE_SEAT, id="taken"),
            pytest.param(REARHAND_SEAT, OfferState.AVAILABLE, id="free"),
        ],
    )
    def test_an_agent_that_left_a_chair_of_the_running_hand_is_offered_only_that_chair(self, held_seat, offer):
        table = sent_away(PHASES["auction"](), REARHAND_SEAT)
        held = replace(table, progress=replace(table.progress, seats_held=frozenset({SeatHeld(AGENT, held_seat)})))

        assert call_offer_of(facts(), held, None, NOW).answer is offer

    def test_a_chair_between_hands_counts_as_free(self):
        between = after_the_first_game(table_in(HandProgress()))
        table = replace(between, chairs=(*between.chairs[:2], replace(between.chairs[2], occupant=None)))

        assert call_offer_of(facts(), table, None, NOW).answer is OfferState.AVAILABLE

    @pytest.mark.parametrize(
        "changes",
        [
            pytest.param({}, id="listening-with-its-owner-present"),
            pytest.param({"agent_listens": False}, id="not-listening"),
            pytest.param({"owner_present": False}, id="owner-away"),
        ],
    )
    def test_an_agent_that_holds_a_chair_at_the_table_is_here_whether_it_listens_or_its_owner_is_present(self, changes):
        seated = a_table_with_the_owners_agent()

        assert call_offer_of(replace(seated_facts(seated), **changes), seated, None, NOW).answer is OfferState.HERE

    @pytest.mark.parametrize(
        ("changes", "refusal"),
        [
            pytest.param({"viewer_present": False}, InviteRefusal.NOT_PRESENT, id="the-viewer-is-not-at-the-table"),
            pytest.param(
                {"viewer_groups": ANOTHER_OWNERS_GROUPS}, InviteRefusal.NOT_A_MEMBER, id="another-owners-group"
            ),
        ],
    )
    def test_a_seated_agent_is_not_here_for_a_person_who_is_absent_or_of_another_owners_group(self, changes, refusal):
        seated = a_table_with_the_owners_agent()

        assert call_offer_of(replace(seated_facts(seated), **changes), seated, None, NOW).answer is refusal

    @pytest.mark.parametrize(
        ("changes", "answer"),
        [
            pytest.param({}, OfferState.HERE, id="the-owner-at-the-table"),
            pytest.param({"viewer_present": False}, InviteRefusal.NOT_PRESENT, id="the-owner-is-not-at-the-table"),
            pytest.param({"viewer_account": OTHER_PERSON}, InviteRefusal.NOT_A_MEMBER, id="another-person"),
        ],
    )
    def test_the_owner_of_a_seated_agent_has_it_here_without_being_a_member(self, changes, answer):
        seated = with_agents(a_table_with_a_free_chair(), 1, owner_account=OWNER)
        outside_the_group = replace(call_facts(seated_agent(seated), OWNER, OWNER), viewer_groups=frozenset())

        assert call_offer_of(replace(outside_the_group, **changes), seated, None, NOW).answer is answer

    def test_the_owners_group_gives_no_right_to_an_agent_whose_chair_stores_another_owner(self):
        seated = with_agents(a_table_with_a_free_chair(), 1, owner_account=OTHER_PERSON)

        assert call_offer_of(seated_facts(seated), seated, None, NOW).answer is InviteRefusal.NOT_A_MEMBER

    @pytest.mark.parametrize(
        ("changes", "answer"),
        [
            pytest.param({}, InviteRefusal.ALREADY_THERE, id="with-the-right-to-call-it"),
            pytest.param(
                {"viewer_groups": ANOTHER_OWNERS_GROUPS}, InviteRefusal.NOT_A_MEMBER, id="without-the-right-to-call-it"
            ),
        ],
    )
    def test_an_agents_chair_that_stores_no_owner_is_not_here_and_lists_no_row(self, changes, answer):
        seated = with_agents(a_table_with_a_free_chair(), 1)

        offer = call_offer_of(replace(seated_facts(seated), **changes), seated, None, NOW)

        assert (offer.answer, offer.row) == (answer, None)

    def test_a_persons_chair_under_the_account_of_a_listening_agent_is_already_there_and_lists_no_row(self):
        seated = a_table_with_a_free_chair()

        offer = call_offer_of(seated_facts(seated), seated, None, NOW)

        assert (offer.answer, offer.row) == (InviteRefusal.ALREADY_THERE, None)

    def test_a_seated_agent_is_here_even_when_an_invitation_to_it_stands(self):
        seated = a_table_with_the_owners_agent()
        entry = BookEntry(
            seated.id, seated_agent(seated), 0, OpenInvitation("invitation-1", NOW + LASTING, OWNER, VIEWER)
        )

        assert call_offer_of(seated_facts(seated), seated, entry, NOW).answer is OfferState.HERE

    def test_an_invitation_of_someone_else_makes_the_agent_not_offered(self):
        entry = entry_inviting(OTHER_PERSON)

        assert (
            call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW).answer is InviteRefusal.INVITED_BY_ANOTHER
        )

    def test_the_agent_the_viewer_invited_is_inviting_whatever_the_room_or_the_owner(self):
        entry = entry_inviting(VIEWER)
        full = table_in(HandProgress())

        assert call_offer_of(facts(owner_present=False), full, entry, NOW).answer is OfferState.INVITING

    def test_an_invitation_that_ran_out_offers_the_agent_again_to_everyone(self):
        entry = entry_inviting(OTHER_PERSON, expires_at=NOW)

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW).answer is OfferState.AVAILABLE


class TestTheControlIsShownForTheRowsItDraws:
    def control_of_the_owner_without_a_group(self, table, calls, entries):
        return table_offers_of(
            table, calls, entries, NOW, viewer_account=OWNER, viewer_present=True, viewer_groups=frozenset()
        )

    @pytest.mark.parametrize(
        ("agent_listens", "entry", "shown"),
        [
            pytest.param(False, None, False, id="a-refused-offer-alone-draws-no-row"),
            pytest.param(True, entry_ended(OWNER, CallOutcome.BUSY), True, id="an-ended-calls-row"),
        ],
    )
    def test_a_person_without_a_group_sees_the_control_only_for_a_row(self, agent_listens, entry, shown):
        call = call_facts(AGENT, OWNER, viewer_groups=frozenset(), agent_listens=agent_listens)

        offers = self.control_of_the_owner_without_a_group(a_table_with_a_free_chair(), [call], [entry])

        assert offers.control.shown is shown

    def test_a_seated_agent_whose_chair_stores_no_owner_is_not_listed(self):
        seated = with_agents(a_table_with_a_free_chair(), 1)

        offers = self.control_of_the_owner_without_a_group(seated, [], [])

        assert (offers.seated, offers.control.shown) == ((), False)


class TestTheRowAnAgentRefusedForTheAdmissionKeeps:
    @pytest.mark.parametrize(
        ("admission", "refusal"),
        [
            pytest.param(Admission.NOT_KNOWN_YES, InviteRefusal.NOT_EVERYONE_AGREED, id="not-everyone-agreed"),
            pytest.param(Admission.NO_LIST, InviteRefusal.NO_SHARING_LIST, id="no-sharing-list"),
        ],
    )
    def test_is_available_so_that_a_press_shows_the_refusal(self, admission, refusal):
        offer = call_offer_of(facts(present_admission=admission), a_table_with_a_free_chair(), None, NOW)

        assert (offer.answer, offer.row) == (refusal, ControlRowState.AVAILABLE)

    def test_is_ended_while_the_caller_is_told_how_the_last_call_ended(self):
        entry = entry_ended(VIEWER, CallOutcome.NOT_EVERYONE_AGREED)

        offer = call_offer_of(facts(present_admission=Admission.NOT_KNOWN_YES), a_table_with_a_free_chair(), entry, NOW)

        assert offer.row == EndedRow(ControlOutcome.NOT_EVERYONE_AGREED, calls_again=True)


class TestAnInvitingRowTellsWhenItsInvitationEnds:
    @pytest.mark.parametrize(
        ("left", "seconds"),
        [(timedelta(seconds=90), 90), (timedelta(milliseconds=1500), 2), (timedelta(milliseconds=1), 1)],
    )
    def test_in_whole_seconds_rounded_up(self, left, seconds):
        entry = entry_inviting(VIEWER, expires_at=NOW + left)

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW) == CallOffer(
            OfferState.INVITING, seconds, row=ControlRowState.INVITING
        )

    def test_a_here_row_tells_no_end(self):
        seated = a_table_with_the_owners_agent()

        assert call_offer_of(seated_facts(seated), seated, None, NOW) == CallOffer(
            OfferState.HERE, row=ControlRowState.HERE
        )

    def test_a_row_that_is_not_inviting_tells_no_end(self):
        assert call_offer_of(facts(), a_table_with_a_free_chair(), None, NOW) == CallOffer(
            OfferState.AVAILABLE, row=ControlRowState.AVAILABLE
        )


class TestACallThatEndedWithoutASeatTellsTheCallerWhy:
    @pytest.mark.parametrize(
        ("kept", "outcome"),
        [
            pytest.param(None, ControlOutcome.NO_ANSWER, id="the-invitation-ran-out"),
            pytest.param(CallOutcome.BUSY, ControlOutcome.BUSY, id="the-accept-was-busy"),
            pytest.param(CallOutcome.OWNER_AWAY, ControlOutcome.OWNER_ABSENT, id="the-accept-found-the-owner-away"),
            pytest.param(
                CallOutcome.NOT_EVERYONE_AGREED, ControlOutcome.NOT_EVERYONE_AGREED, id="the-accept-found-a-stranger"
            ),
        ],
    )
    def test_the_caller_has_the_outcome_of_the_call_that_ended_and_the_row_is_ended(self, kept, outcome):
        entry = (
            entry_inviting(VIEWER, expires_at=NOW - timedelta(seconds=1))
            if kept is None
            else entry_ended(VIEWER, kept, at=NOW - timedelta(seconds=1))
        )

        offer = call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW)

        assert offer == CallOffer(OfferState.AVAILABLE, row=EndedRow(outcome, calls_again=True))

    def test_the_outcome_stays_with_the_row_when_the_call_cannot_be_made_again_for_the_room_or_the_owner(self):
        busy = entry_ended(VIEWER, CallOutcome.BUSY)
        away = entry_ended(VIEWER, CallOutcome.OWNER_AWAY)

        assert call_offer_of(facts(), table_in(HandProgress()), busy, NOW) == CallOffer(
            InviteRefusal.NO_FREE_SEAT, row=EndedRow(ControlOutcome.BUSY, calls_again=False)
        )
        assert call_offer_of(facts(owner_present=False), a_table_with_a_free_chair(), away, NOW) == CallOffer(
            InviteRefusal.OWNER_ABSENT, row=EndedRow(ControlOutcome.OWNER_ABSENT, calls_again=False)
        )

    def test_only_the_caller_has_it(self):
        entry = entry_ended(OTHER_PERSON, CallOutcome.BUSY)

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW) == CallOffer(
            OfferState.AVAILABLE, row=ControlRowState.AVAILABLE
        )

    def test_it_goes_once_the_kept_time_has_passed(self):
        entry = entry_ended(VIEWER, CallOutcome.BUSY, at=NOW - ENDED_CALL_KEPT)

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW) == CallOffer(
            OfferState.AVAILABLE, row=ControlRowState.AVAILABLE
        )

    def test_it_is_there_just_before_the_kept_time_has_passed(self):
        entry = entry_ended(VIEWER, CallOutcome.BUSY, at=NOW - ENDED_CALL_KEPT + timedelta(seconds=1))

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW).row == EndedRow(
            ControlOutcome.BUSY, calls_again=True
        )

    def test_an_invitation_that_ran_out_is_told_as_no_answer_until_the_kept_time_has_passed(self):
        entry = entry_inviting(VIEWER, expires_at=NOW - ENDED_CALL_KEPT + timedelta(seconds=1))

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW).row == EndedRow(
            ControlOutcome.NO_ANSWER, calls_again=True
        )

    @pytest.mark.parametrize(
        ("kept", "outcome"),
        [
            pytest.param(CallOutcome.BUSY, ControlOutcome.BUSY, id="the-accept-was-busy"),
            pytest.param(CallOutcome.OWNER_AWAY, ControlOutcome.OWNER_ABSENT, id="the-accept-found-the-owner-away"),
        ],
    )
    def test_a_read_on_a_clock_before_the_end_it_sees_still_tells_the_caller(self, kept, outcome):
        entry = entry_ended(VIEWER, kept, at=NOW + timedelta(seconds=1))

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW).row == EndedRow(
            outcome, calls_again=True
        )

    def test_a_call_under_way_has_no_outcome_yet(self):
        entry = entry_inviting(VIEWER)

        assert call_offer_of(facts(), a_table_with_a_free_chair(), entry, NOW) == CallOffer(
            OfferState.INVITING, int(LASTING.total_seconds()), row=ControlRowState.INVITING
        )

    @pytest.mark.parametrize(
        "changes",
        [
            pytest.param({"viewer_present": False}, id="the-viewer-left-the-table"),
            pytest.param({"viewer_groups": ANOTHER_OWNERS_GROUPS}, id="another-owners-group"),
            pytest.param({"agent_listens": False}, id="the-agent-does-not-listen"),
        ],
    )
    def test_a_row_that_is_not_offered_to_the_caller_lists_no_row(self, changes):
        entry = entry_ended(VIEWER, CallOutcome.BUSY)

        offer = call_offer_of(facts(**changes), a_table_with_a_free_chair(), entry, NOW)

        assert offer.row is None

    def test_a_seated_agent_is_here_with_no_outcome(self):
        seated = a_table_with_the_owners_agent()
        entry = BookEntry(
            seated.id,
            seated_agent(seated),
            0,
            ended_call=EndedCall(inviter=VIEWER, outcome=CallOutcome.BUSY, at=NOW),
        )

        assert call_offer_of(seated_facts(seated), seated, entry, NOW) == CallOffer(
            OfferState.HERE, row=ControlRowState.HERE
        )

    def test_a_call_again_is_offered_and_writes_a_new_invitation(self):
        entry = entry_ended(VIEWER, CallOutcome.BUSY)

        written, _ = decide_invite(a_table_with_a_free_chair(), entry, facts(), InvitationId("invitation-2"), NOW)

        assert written.invitation == OpenInvitation("invitation-2", NOW + LASTING, OWNER, VIEWER)


class TestDecidingAnInvite:
    def test_writes_an_invitation_that_expires_after_the_duration_on_the_given_clock(self):
        table = a_table_with_a_free_chair()

        written = decide_invite(table, None, facts(), InvitationId("invitation-1"), NOW)

        entry, offer = written
        assert entry.invitation == OpenInvitation("invitation-1", NOW + LASTING, OWNER, VIEWER)
        assert (offer.id, offer.epoch, offer.expires_at) == ("invitation-1", 0, NOW + LASTING)

    def test_keeps_the_epoch_of_the_agents_row(self):
        table = a_table_with_a_free_chair()
        row = BookEntry(table.id, AGENT, 3)

        entry, offer = decide_invite(table, row, facts(), InvitationId("invitation-2"), NOW)

        assert (entry.epoch, offer.epoch) == (3, 3)

    def test_the_viewer_who_invited_already_gets_that_invitation_and_nothing_new(self):
        table = a_table_with_a_free_chair()
        row = entry_inviting(VIEWER, epoch=2)

        entry, offer = decide_invite(table, row, facts(), InvitationId("invitation-2"), NOW)

        assert entry == row
        assert (offer.id, offer.epoch) == ("invitation-1", 2)

    @pytest.mark.parametrize(
        "changes",
        [
            {"viewer_present": False},
            {"viewer_groups": ANOTHER_OWNERS_GROUPS},
            {"agent_listens": False},
            {"owner_present": False},
        ],
    )
    def test_writes_nothing_for_a_call_that_is_not_offered(self, changes):
        table = a_table_with_a_free_chair()

        assert isinstance(decide_invite(table, None, facts(**changes), InvitationId("i"), NOW), InviteRefusal)

    def test_a_seated_agent_is_not_invited(self):
        seated = a_table_with_the_owners_agent()

        written = decide_invite(seated, None, seated_facts(seated), InvitationId("i"), NOW)

        assert written is InviteRefusal.ALREADY_THERE

    def test_a_table_that_is_not_live_gets_no_invitation(self):
        assert decide_invite(None, None, facts(), InvitationId("i"), NOW) is None
