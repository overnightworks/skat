"""A table is a member place: an agent is a member of it exactly while it holds a chair there or an invitation to it
is open, so the book stores the open invitations, the calls that ended without a seat until their inviter was told,
and each pair's epoch, never the membership itself.
"""

import math
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

from agents import calling as core
from agents.member import (
    AcceptInvitationArguments,
    AcceptInvitationRefusal,
    DeclineInvitationArguments,
    DeclineInvitationRefusal,
    Invitation,
    PlaceRef,
    Standing,
    StandingState,
)

from skat.table.auction_plans import sit_with_plans
from skat.table.records import Chair, EndedTable, Occupant, OpaqueId, TableId, TableRecord, TurnStatement
from skat.table.rules import (
    free_seat_for,
    hand_was_dealt,
    lowest_free_seat,
    seat_of,
    seated_accounts,
    seated_people,
    waits_for_a_person,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from datetime import datetime

    from agents.sharing import Admission

    from skat.table.records import Actor, NewHand
    from skat.table.transactions import TableTransactions

__all__ = [
    "ENDED_CALL_KEPT",
    "TABLE_PLACE_KIND",
    "AcceptDecision",
    "AcceptResult",
    "Acceptance",
    "BookEntry",
    "CallFacts",
    "CallOffer",
    "CallRow",
    "EndedRow",
    "InvitationId",
    "MemberBook",
    "OpenInvitation",
    "SeatedAccounts",
    "SeatedAgent",
    "SeatedOffer",
    "TableOffers",
    "agent_in_chair",
    "agent_owner_at",
    "agents_seated_at",
    "agents_told_of_new_seating",
    "agents_told_of_stream",
    "book_after_send_away",
    "decide_accept",
    "decide_invite",
    "decline_invitation",
    "ended_by_owner_leaving",
    "keep_turn_state",
    "offers_at",
    "seated_accounts_of",
    "seated_agents",
    "standing_state_at",
    "standings_among",
    "standings_of",
    "table_offers_of",
]


# How long a book row keeps a call that ended, so the person who called is told how it ended; the row forgets its
# inviter at the first read after.
ENDED_CALL_KEPT: Final = timedelta(seconds=30)

TABLE_PLACE_KIND: Final = "table"


class InvitationId(OpaqueId):
    """The id of an invitation."""


@dataclass(frozen=True)
class OpenInvitation:
    """An invitation as stored, with the owner and inviter it is bound to. It stands until `expires_at` and goes when
    the call ends; only the inviter stays, in the entry's ended call, until the outcome was told."""

    id: str
    expires_at: datetime
    owner_account: str
    inviter_account: str


@dataclass(frozen=True)
class BookEntry:
    """The book's row of one agent at one table: the table's epoch for it, and the invitation if one is open or else
    the call that ended without a seat, which the row keeps until its inviter was told.
    """

    table_id: TableId
    agent_account: str
    epoch: int = 0
    invitation: OpenInvitation | None = None
    ended_call: core.EndedCall | None = None


@dataclass(frozen=True)
class CallFacts:
    """What the host gathered for one person's call to one agent: the person, whether it is at the table and the groups
    that grant its right to an owner's agents, and the agent with whether it listens and who it works for.
    `present_admission` is whether everyone at the table said yes to agents, which the table service reads under the
    table's lock; None where the app has not adopted the admission.
    """

    viewer_account: str
    viewer_present: bool
    viewer_groups: frozenset[str]
    agent_account: str
    agent_listens: bool
    owner_account: str
    owner_present: bool
    present_admission: Admission | None = None


@dataclass(frozen=True)
class EndedRow:
    """The row of an agent whose call with the caller ended, with how it ended and whether a press on it calls the
    agent again.
    """

    outcome: core.ControlOutcome
    calls_again: bool


OpenRow = Literal[core.ControlRowState.AVAILABLE, core.ControlRowState.INVITING, core.ControlRowState.HERE]
CallRow = OpenRow | EndedRow


@dataclass(frozen=True)
class CallOffer:
    """What a call to one agent comes to now; `ends_in_seconds` is the whole seconds an open invitation still stands,
    and `row` the state the control draws the agent's row in, an ended row with how the caller's last call ended,
    None where the agent is not listed.
    """

    answer: core.OfferState | core.InviteRefusal
    ends_in_seconds: int | None = None
    row: CallRow | None = None


@dataclass(frozen=True)
class SeatedAgent:
    """An agent that holds a chair at a table, by account, the name its chair shows and the owner its chair stores,
    None for a chair that stores none.
    """

    account: str
    name: str
    owner: str | None


@dataclass(frozen=True)
class SeatedOffer:
    """The offer of a seated agent that no call named."""

    account: str
    name: str
    offer: CallOffer


@dataclass(frozen=True)
class TableOffers:
    """The offers of the named calls, in their order, those of the seated agents no call named, and what the control
    shows of them all.
    """

    listed: tuple[CallOffer, ...]
    seated: tuple[SeatedOffer, ...]
    control: core.ControlView


@dataclass(frozen=True)
class Acceptance:
    """What an agent's accept names: the place's id as the agent wrote it, the invitation's id and epoch, and the days
    its runner keeps what it remembers of its stay, None when it names none.
    """

    table_id: str
    invitation_id: str
    epoch: int
    keep_days: int | None = None

    @property
    def arguments(self) -> AcceptInvitationArguments:
        return AcceptInvitationArguments(
            place=PlaceRef(kind=TABLE_PLACE_KIND, id=self.table_id), invitation=self.invitation_id, epoch=self.epoch
        )


@dataclass(frozen=True)
class AcceptDecision:
    """The table and the agent's book row after an accept; a refusal other than stale ends the invitation."""

    table: TableRecord
    entry: BookEntry
    refusal: AcceptInvitationRefusal | None = None


@dataclass(frozen=True)
class AcceptResult:
    """What an accept did: why it seated nobody, and whether the table shows a game's result, for which the seated
    agent counts as ready, which may complete the marks for the next deal.
    """

    refusal: AcceptInvitationRefusal | None = None
    result_pending: bool = False


class MemberBook(Protocol):
    def locked_book_entry(self, table_id: TableId, agent_account: str) -> BookEntry | None:
        """The agent's row at the table, locked for the transaction, or None when the book holds none."""
        ...

    def locked_book_entries_of(self, agent_account: str) -> tuple[BookEntry, ...]:
        """Every row of the agent, each locked for the transaction, in table id order."""
        ...

    def locked_book_entries_at(self, table_id: TableId) -> tuple[BookEntry, ...]:
        """Every row the book holds at the table, each locked for the transaction, in agent account order."""
        ...

    def save_book_entry(self, entry: BookEntry) -> None:
        """Write the row, adding it when the book holds none for the pair."""
        ...

    def book_accounts_at(self, table_id: TableId) -> frozenset[str]:
        """Every agent the book holds a row of at the table."""
        ...


def _core_entry(entry: BookEntry) -> core.BookEntry:
    stored = entry.invitation
    invitation = (
        None
        if stored is None
        else core.OpenInvitation(
            id=stored.id,
            expires_at=stored.expires_at,
            owner=stored.owner_account,
            bound_to=entry.table_id.value,
            inviter=stored.inviter_account,
        )
    )
    return core.BookEntry(epoch=entry.epoch, invitation=invitation, ended_call=entry.ended_call)


def _row_of(table_id: TableId, agent_account: str, entry: core.BookEntry) -> BookEntry:
    invitation = entry.invitation
    stored = (
        None
        if invitation is None
        else OpenInvitation(invitation.id, invitation.expires_at, invitation.owner, invitation.inviter)
    )
    return BookEntry(table_id, agent_account, entry.epoch, stored, entry.ended_call)


def ended_by_owner_leaving(entries: Iterable[BookEntry], owner_account: str, now: datetime) -> tuple[BookEntry, ...]:
    """The entries whose open invitation is bound to the owner, each with that invitation ended as of now with the
    outcome owner away, to keep for its caller to be told how it ended; the others are left out.
    """
    ended: list[BookEntry] = []
    for entry in entries:
        read = _core_entry(entry)
        left = core.owner_left(read, now=now)
        if left is not None and read.invitation is not None and read.invitation.owner == owner_account:
            ended.append(_row_of(entry.table_id, entry.agent_account, left.entry))
    return tuple(ended)


def _forgotten_when_told(entry: BookEntry, now: datetime) -> BookEntry:
    """The entry without the call that ended and was kept long enough, so its inviter's id is not kept."""
    read = _core_entry(entry)
    forgotten = core.forget_told(read, now=now, told_for=ENDED_CALL_KEPT)
    return entry if forgotten is read else _row_of(entry.table_id, entry.agent_account, forgotten)


def _agent_of(chair: Chair) -> Occupant | None:
    """The occupant of the chair when it is an agent; None for a person and a free chair."""
    return chair.occupant if chair.occupant is not None and chair.occupant.is_agent else None


def seated_agents(table: TableRecord) -> tuple[SeatedAgent, ...]:
    """The agents that hold a chair at the table, in chair order."""
    return tuple(
        SeatedAgent(agent.account_id, agent.display_name, agent.owner_account)
        for chair in table.chairs
        if (agent := _agent_of(chair))
    )


def agent_in_chair(table: TableRecord, seat: int) -> str | None:
    """The account of the agent that holds the chair `seat`; None for a person, a free chair and a seat not there."""
    return next(
        (agent.account_id for chair in table.chairs if chair.seat == seat and (agent := _agent_of(chair))), None
    )


def agents_seated_at(table: TableRecord) -> frozenset[str]:
    """The accounts of the agents that hold a chair at the table."""
    return frozenset(agent.account for agent in seated_agents(table))


def agents_told_of_new_seating(before: TableRecord, after: TableRecord) -> frozenset[str]:
    """The agents seated at a dealt table after a commit that changed who sits there: whether the table waits for a
    person follows its chairs, so each of them may read another state.
    """
    changed = seated_accounts(before) != seated_accounts(after)
    return agents_seated_at(after) if changed and hand_was_dealt(after) else frozenset()


def agents_told_of_stream(table: TableRecord, account_id: str) -> frozenset[str]:
    """The agents seated at a dealt table when a stream of the account arrived or ended: only a person seated there
    moves whether the table waits for a person.
    """
    seated_person = account_id in seated_people(table)
    return agents_seated_at(table) if seated_person and hand_was_dealt(table) else frozenset()


def at_the_table(table: TableRecord, connected_accounts: frozenset[str]) -> frozenset[str]:
    """Who counts as at the table for a person's call: whoever holds an open stream on it and whoever holds a chair."""
    return connected_accounts | {chair.occupant.account_id for chair in table.chairs if chair.occupant is not None}


@dataclass(frozen=True)
class SeatedAccounts:
    """Who holds each occupied chair of a table, with the version of the table that read them."""

    version: int
    account_by_seat: Mapping[int, str]


def seated_accounts_of(table: TableRecord) -> SeatedAccounts:
    return SeatedAccounts(
        table.version, {chair.seat: chair.occupant.account_id for chair in table.chairs if chair.occupant is not None}
    )


def agent_owner_at(table: TableRecord, agent_account: str) -> str | None:
    """The owner stored by the chair the agent holds; None when no agent's chair holds the account or it stores none."""
    return next((agent.owner for agent in seated_agents(table) if agent.account == agent_account), None)


def _core_call_facts(facts: CallFacts, table: TableRecord) -> core.CallFacts:
    """The call as core reads it at the live table: a chair left open by a hand that waits for a sitter is free, but an
    agent that left a chair of that hand is offered that chair only.
    """
    return core.CallFacts(
        inviter=facts.viewer_account,
        inviter_present=facts.viewer_present,
        inviter_groups=facts.viewer_groups,
        agent_listens=facts.agent_listens,
        agent_seated=seat_of(table, facts.agent_account) is not None,
        owner=facts.owner_account,
        owner_at=core.OwnerAt.AT_BINDING if facts.owner_present else core.OwnerAt.ABSENT,
        bound_to=table.id.value,
        seat_free=free_seat_for(table, facts.agent_account) is not None,
        present_admission=facts.present_admission,
    )


def _offer_of(facts: CallFacts, table: TableRecord, entry: BookEntry | None, now: datetime) -> core.Offer:
    """What the person's call to the agent comes to: for an agent whose chair stores its owner, whether the person may
    send it away; for any other, core's order of refusals, which finds a chair that stores none already there.
    """
    if (owner := agent_owner_at(table, facts.agent_account)) is not None:
        return _seated_offer_of(
            owner,
            viewer_account=facts.viewer_account,
            viewer_present=facts.viewer_present,
            viewer_groups=facts.viewer_groups,
            now=now,
        )
    return core.offer(None if entry is None else _core_entry(entry), _core_call_facts(facts, table), now=now)


def _seated_offer_of(
    owner: str, *, viewer_account: str, viewer_present: bool, viewer_groups: frozenset[str], now: datetime
) -> core.Offer:
    """What core answers about a person and an agent of `owner` that holds a chair, to which a table's own rules give
    no right beside.
    """
    seated = core.SeatedFacts(
        viewer=viewer_account,
        viewer_present=viewer_present,
        viewer_groups=viewer_groups,
        owner=owner,
        place_right=False,
    )
    return core.offer(None, seated, now=now)


def _call_offer(offer: core.Offer, entry: BookEntry | None, viewer_account: str, now: datetime) -> CallOffer:
    """What a call to one agent comes to now, with how long the invitation of an inviting row stands, in whole seconds
    on the same clock, and how the caller's last call ended. The outcome is told wherever the person could call the
    agent again and where only the room, the owner or a person at the table who has not said yes to agents stands in the
    way, which are the three reasons an accept ends a call with.
    """
    ends_in_seconds = None if offer.ends_at is None else math.ceil((offer.ends_at - now).total_seconds())
    read = None if entry is None else _core_entry(entry)
    told = core.told_outcome(read, viewer_account, now=now, told_for=ENDED_CALL_KEPT)
    return CallOffer(offer.answer, ends_in_seconds, _call_row(offer, told))


def _call_row(offer: core.Offer, told: core.ControlOutcome | None) -> CallRow | None:
    """The row core draws for the offer, an ended one with the told outcome core draws it for and core's answer to
    whether it calls again, None where core lists no row.
    """
    match core.control_row(offer, told), told:
        case core.ControlRowState.ENDED, core.ControlOutcome() as outcome:
            return EndedRow(outcome, core.calls_again(offer))
        case (
            core.ControlRowState.AVAILABLE | core.ControlRowState.INVITING | core.ControlRowState.HERE
        ) as open_row, _:
            return open_row
        case _:
            return None


def _drawn_state(row: CallRow | None) -> core.ControlRowState | None:
    return core.ControlRowState.ENDED if isinstance(row, EndedRow) else row


def table_offers_of(
    table: TableRecord,
    calls: Sequence[CallFacts],
    entries: Sequence[BookEntry | None],
    now: datetime,
    *,
    viewer_account: str,
    viewer_present: bool,
    viewer_groups: frozenset[str],
) -> TableOffers:
    """Each call's offer from the agent's book row, the offer of each seated agent no call names whose chair stores
    its owner, and what the control shows of the rows: it is full when the table has no free chair, whatever the
    offers.
    """
    named = {call.agent_account for call in calls}
    listed = tuple(
        _call_offer(_offer_of(call, table, entry, now), entry, call.viewer_account, now)
        for call, entry in zip(calls, entries, strict=True)
    )
    seated = tuple(
        SeatedOffer(
            agent.account,
            agent.name,
            _call_offer(
                _seated_offer_of(
                    agent.owner,
                    viewer_account=viewer_account,
                    viewer_present=viewer_present,
                    viewer_groups=viewer_groups,
                    now=now,
                ),
                None,
                viewer_account,
                now,
            ),
        )
        for agent in seated_agents(table)
        if agent.account not in named and agent.owner is not None
    )
    control = core.control_view(
        [_drawn_state(offer.row) for offer in (*listed, *(agent.offer for agent in seated))],
        viewer_present=viewer_present,
        viewer_groups=viewer_groups,
        place_right=False,
        seat_free=lowest_free_seat(table) is not None,
    )
    return TableOffers(listed, seated, control)


def offers_at(
    transactions: TableTransactions,
    table_id: TableId,
    calls: Sequence[CallFacts],
    now: datetime,
    *,
    viewer_account: str,
    viewer_present: bool,
    viewer_groups: frozenset[str],
    admission_at: Callable[[TableRecord], Admission | None],
) -> TableOffers | EndedTable | None:
    """Each call's offer and, from the same read of the table and the agents' rows, the offer of each seated agent no
    call names, for the viewer's facts, with what the control shows; what stays of the table when it ended, None when
    no table has the id. The calls read `admission_at` of the table as the admission of everyone present.
    """
    with transactions.begin() as transaction:
        if not isinstance(table := transaction.table(table_id), TableRecord):
            return table
        entries = [transaction.locked_book_entry(table_id, call.agent_account) for call in calls]
    admission = admission_at(table)
    return table_offers_of(
        table,
        [replace(call, present_admission=admission) for call in calls],
        entries,
        now,
        viewer_account=viewer_account,
        viewer_present=viewer_present,
        viewer_groups=viewer_groups,
    )


def decide_invite(
    table: TableRecord | None, entry: BookEntry | None, facts: CallFacts, invitation_id: InvitationId, now: datetime
) -> tuple[BookEntry, Invitation] | core.InviteRefusal | None:
    """The agent's row with the new invitation, which expires after core's `INVITATION_SECONDS` from `now`, and what
    the agent is shown of it; or, for a person who already invited the agent, the row as it is; or why core refuses the
    call; None when no live table is given.
    """
    if table is None:
        return None
    invited = core.invite(
        None if entry is None else _core_entry(entry),
        _core_call_facts(facts, table),
        invitation_id=invitation_id.value,
        now=now,
    )
    if isinstance(invited, core.InviteRefusal):
        return invited
    return _row_of(table.id, facts.agent_account, invited.entry), invited.invitation


def decide_accept(
    table: TableRecord,
    entry: BookEntry,
    agent: Actor,
    owner_account: str | None,
    acceptance: Acceptance,
    *,
    owner_present: bool,
    present_admission: Admission | None,
    now: datetime,
    new_hand: NewHand | None,
) -> AcceptDecision:
    """Seat the agent at the chair it held in the running hand, or at the lowest free chair when it holds no mark of
    the running hand, through the sit decision, or refuse; core decides which.

    Stale changes nothing, a token that names no owner included. Without the owner at the table the accept is
    `sponsor_away`, and with no free chair for the agent (the chair it held in the running hand being taken
    included) `busy`; both end the invitation as of now and keep it for its caller to be told how it ended. Where
    `present_admission` says someone at the table is not known yes the accept is `not_everyone_agreed`, which ends the
    invitation as well, and under no valid list `no_sharing_list`, which leaves it standing. Skat checks no lease at
    an accept.
    """
    stale = AcceptDecision(table, entry, AcceptInvitationRefusal.STALE_INVITATION)
    if owner_account is None:
        return stale
    seat = free_seat_for(table, agent.account_id)
    read = _core_entry(entry)
    decided = core.check_accept(
        read,
        acceptance.arguments,
        core.AcceptFacts(
            lease_owner=owner_account,
            owner_at=core.OwnerAt.AT_BINDING if owner_present else core.OwnerAt.ABSENT,
            agent_seated=seat_of(table, agent.account_id) is not None,
            seat_free=seat is not None,
            present_admission=present_admission,
        ),
        now=now,
    )
    if isinstance(decided, core.AcceptRefused):
        if decided.ended is None:
            return AcceptDecision(table, entry, decided.refusal)
        return AcceptDecision(table, _row_of(entry.table_id, entry.agent_account, decided.ended.entry), decided.refusal)
    # Core accepts only where a chair is free for the agent.
    sat = sit_with_plans(table, agent, cast("int", seat), new_hand, now, keep_days=acceptance.keep_days).table
    return AcceptDecision(sat, _row_of(entry.table_id, entry.agent_account, decided.entry))


def accept_without_row(accepted: AcceptInvitationArguments, now: datetime) -> AcceptInvitationRefusal:
    """Why core refuses an accept for which skat holds no book row: a place that names no readable table, or a table
    with no row of the agent's. Core alone decides; the facts are the ones an accept with no row never reads.
    """
    facts = core.AcceptFacts(lease_owner=None, owner_at=core.OwnerAt.ABSENT, agent_seated=False, seat_free=False)
    # Core accepts no missing row.
    return cast("core.AcceptRefused", core.check_accept(None, accepted, facts, now=now)).refusal


def decline_without_row(decline: DeclineInvitationArguments, now: datetime) -> DeclineInvitationRefusal:
    """Why core refuses a decline for which skat holds no book row; see `accept_without_row`."""
    # Core ends no missing row.
    return cast("DeclineInvitationRefusal", core.check_decline(None, decline, now=now))


def _decided_decline(
    entry: BookEntry, decline: DeclineInvitationArguments, now: datetime
) -> BookEntry | DeclineInvitationRefusal:
    """The row that keeps the declined invitation closed, for its caller to be told how it ended, or why the decline is
    not taken; core decides, and a decline seats nobody.
    """
    read = _core_entry(entry)
    decided = core.check_decline(read, decline, now=now)
    if isinstance(decided, DeclineInvitationRefusal):
        return decided
    # Core ends only an open invitation.
    return _row_of(entry.table_id, entry.agent_account, decided.entry)


def decline_invitation(
    transactions: TableTransactions, agent_account: str, decline: DeclineInvitationArguments, now: datetime
) -> DeclineInvitationRefusal | None:
    """End the invitation the agent names as declined, in one transaction under the agent's book row lock, or say why
    not; a decline seats nobody.
    """
    table_id = TableId.parse(decline.place.id) if decline.place.kind == TABLE_PLACE_KIND else None
    if table_id is None:
        return decline_without_row(decline, now)
    with transactions.begin() as transaction:
        entry = transaction.locked_book_entry(table_id, agent_account)
        if entry is None:
            return decline_without_row(decline, now)
        decided = _decided_decline(entry, decline, now)
        if isinstance(decided, DeclineInvitationRefusal):
            return decided
        transaction.save_book_entry(decided)
    return None


type HeldState = Literal[StandingState.ACTIVE, StandingState.PAUSED]


def standing_state_at(table: TableRecord, streaming: Mapping[str, frozenset[str]] | None) -> HeldState:
    """The state the agent holds at the table: paused while the table waits for a person, active otherwise.

    `streaming` is who streams at each table on any pod, None when the roster cannot be read or cannot yet vouch for
    anybody's absence: the table then stays active, since pausing every dealt table would cancel the agents' turns.
    """
    if streaming is not None and waits_for_a_person(table, streaming.get(table.id.value, frozenset())):
        return StandingState.PAUSED
    return StandingState.ACTIVE


def standings_among(
    entries: Iterable[BookEntry],
    held: Mapping[TableId, HeldState],
    *,
    serves_view: bool,
    now: datetime,
) -> tuple[Standing, ...]:
    """An agent's standing: every table it holds a chair at in the state `held` names, and every table with an open
    invitation it holds no chair at as invited, in table id order; `serves_view` is whether the agent's lease runs,
    which counts for the tables it holds a chair at.
    """
    read = {entry.table_id: _core_entry(entry) for entry in entries}
    standings = (
        core.standing(
            read.get(table_id),
            PlaceRef(kind=TABLE_PLACE_KIND, id=table_id.value),
            held=held.get(table_id),
            serves_view=serves_view and table_id in held,
            parent=None,
            now=now,
        )
        for table_id in sorted(held.keys() | read.keys(), key=lambda table_id: table_id.value)
    )
    return tuple(standing for standing in standings if standing is not None)


def standings_of(
    transactions: TableTransactions,
    agent_account: str,
    *,
    serves_view: bool,
    streaming: Mapping[str, frozenset[str]] | None,
    now: datetime,
) -> tuple[Standing, ...]:
    """Every table the agent holds a chair at or has an open invitation to, from one read; the read forgets an
    ended call of the agent, or an invitation that ran out, once it was told long enough by `now`, and reads each
    table it holds a chair at again for its chairs and whether a hand was dealt, to state it as `standing_state_at`
    does. That read takes no lock on the table's row, so it holds no command back; a table that no longer seats the
    agent by then is left out.
    """
    with transactions.begin() as transaction:
        entries = transaction.locked_book_entries_of(agent_account)
        kept = tuple(_forgotten_when_told(entry, now) for entry in entries)
        for before, after in zip(entries, kept, strict=True):
            if after != before:
                transaction.save_book_entry(after)
        read_tables = (transaction.unlocked_table(each.table_id) for each in transaction.tables_of(agent_account))
        held: dict[TableId, HeldState] = {
            table.id: standing_state_at(table, streaming)
            for table in read_tables
            if isinstance(table, TableRecord) and seat_of(table, agent_account) is not None
        }
    return standings_among(kept, held, serves_view=serves_view, now=now)


def book_after_send_away(entry: BookEntry | None, table_id: TableId, agent_account: str) -> BookEntry:
    """The agent's row once it was sent away: the epoch raised and any invitation to this table cleared, so an accept
    of an older epoch is stale and the standing no longer offers the place; a missing row counts as epoch 0.
    """
    return _row_of(table_id, agent_account, core.after_send_away(None if entry is None else _core_entry(entry)))


def keep_turn_state(
    transactions: TableTransactions,
    account_id: str,
    table_id: str,
    stopped: str | None,
    thinking: bool,
    now: datetime,
) -> bool:
    """Keep what the account states about its turns at the table for the chair it sits at, in place of its last
    statement, under the table's row lock and without raising the version; False, and nothing kept, when the account
    holds no chair at a live table with that id.
    """
    if (identifier := TableId.parse(table_id)) is None:
        return False
    with transactions.begin() as transaction:
        table = transaction.locked_table(identifier)
        own = None if table is None else seat_of(table, account_id)
        if own is None:
            return False
        transaction.save_turn_state(identifier, replace(own, turn_state=TurnStatement(stopped, thinking, now)))
    return True
