import copy
import secrets
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final, Self

from agents import calling as core

from skat.table import auction_plans
from skat.table.command_log import command_step, noted, refusal_facts
from skat.table.ending import end_unplayed_table, forget_ended_tables, stop_playing, unplayed_tables
from skat.table.lobby import LobbyReads
from skat.table.member_place import (
    Acceptance,
    AcceptResult,
    InvitationId,
    TableOffers,
    accept_without_row,
    agents_seated_at,
    agents_told_of_new_seating,
    agents_told_of_stream,
    decide_accept,
    decide_invite,
    decline_invitation,
    keep_turn_state,
    offers_at,
    standings_of,
)
from skat.table.member_view import (
    ViewSignal,
    view_recipients,
)
from skat.table.nudge_seat import NudgeResult, nudge_seat
from skat.table.records import (
    Actor,
    AddressedCommand,
    CommandKind,
    CreateTable,
    Decision,
    EntryTraces,
    Refusal,
    SendAway,
    SitDown,
    StopPlaying,
    TableId,
    TableRecord,
    VersionedCommand,
)
from skat.table.rules import (
    CREATE_TABLE_COMMAND,
    NEXT_DEAL_PAUSE_SECONDS,
    SIT_DOWN_COMMAND,
    Attendance,
    CommandIdReusedError,
    command_receipt,
    create_receipt,
    decide_create,
    drawn_hand,
    hand_ended,
    hand_was_dealt,
    is_deal_or_step_of_play,
    present_at,
    replayed_decision,
    replayed_table,
    result_pending,
    sit_deals,
    sit_payload,
)
from skat.table.send_away import (
    SEND_AWAY_COMMAND,
    decide_send_away_by,
    earlier_send_away,
    save_book_after_send_away,
    send_away_payload,
)
from skat.table.server_steps import ServerSteps
from skat.table.sharing import Sharing, agent_admission, join_admission, sharing_refusal
from skat.table.table_reads import TableReads
from skat.table.transactions import retried_on_duplicate_receipt, save_traced
from skat.table.views import CommandResult, TableView, view_of

if TYPE_CHECKING:
    import random
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from contextlib import AbstractContextManager

    from agents.member import (
        AcceptInvitationArguments,
        AcceptInvitationRefusal,
        DeclineInvitationArguments,
        DeclineInvitationRefusal,
        Invitation,
        Standing,
    )
    from logline import StepTimer

    from skat.table.member_place import CallFacts
    from skat.table.nudging import NudgeRequest
    from skat.table.records import EndedTable
    from skat.table.transactions import TableTransaction, TableTransactions

__all__ = ["CommandIdReusedError", "CommandResult", "TableService"]


# Refusals that change with who may sit and what the list says, so no retry key keeps them.
_NO_OUTCOME_REFUSALS: Final = frozenset({Refusal.NOT_ALLOWED, Refusal.NOT_EVERYONE_AGREED, Refusal.NO_SHARING_LIST})


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class _Hooks:
    """What a service tells or asks beyond its own table work; each `with_*` of the service replaces one field."""

    standings_changed: Callable[[frozenset[str]], None] = lambda _accounts: None
    view_changed: ViewSignal = lambda _table_id, _accounts: None
    tools_changed: Callable[[frozenset[str]], None] = lambda _accounts: None
    trace: Callable[[], str | None] = lambda: None
    sharing: Sharing | None = None


class TableService(LobbyReads, TableReads):
    """The table commands and views; every command is one transaction."""

    def __init__(
        self,
        transactions: TableTransactions,
        new_table_id: Callable[[], TableId] = TableId.random,
        random_source: random.Random | None = None,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._transactions = transactions
        self.hooks = _Hooks()
        self._now = now
        self._new_table_id = new_table_id
        self._random_source = secrets.SystemRandom() if random_source is None else random_source

    def _clone(self) -> Self:
        return copy.copy(self)

    def with_standing_signal(self, signal: Callable[[frozenset[str]], None]) -> TableService:
        """The same service where each commit that changes whether an agent is a member of a table tells `signal` the
        agents it concerns, after the commit and on the thread the command ran on; no change tells it nothing.
        """
        clone = self._clone()
        clone.hooks = replace(self.hooks, standings_changed=signal)
        return clone

    def with_view_signal(self, signal: ViewSignal) -> TableService:
        """The same service where each commit that raised a table's version tells `signal` the table and the agents
        seated at it after the commit, on the thread the command ran on; a change that raised nothing tells it nothing.
        """
        clone = self._clone()
        clone.hooks = replace(self.hooks, view_changed=signal)
        return clone

    def with_tools_signal(self, signal: Callable[[frozenset[str]], None]) -> TableService:
        """The same service where each commit that seats an agent or frees its chair tells `signal` the agents it
        concerns, after the commit and on the thread the command ran on; no change tells it nothing.
        """
        clone = self._clone()
        clone.hooks = replace(self.hooks, tools_changed=signal)
        return clone

    def with_sharing(self, sharing: Sharing) -> TableService:
        """The same service where an agent and a person not known yes to agents never share a table: once the table's
        own rules admit a sit, one that would bring them together is refused, as are an agent's call and accept.
        """
        clone = self._clone()
        clone.hooks = replace(self.hooks, sharing=sharing)
        return clone

    def with_trace(self, trace: Callable[[], str | None]) -> TableService:
        """The same service where each commit that saves a table stores what `trace` answers, read on the thread the
        command ran on, as the trace its version and its acts entered in; an answer of None stores none.
        """
        clone = self._clone()
        clone.hooks = replace(self.hooks, trace=trace)
        return clone

    def create(self, actor: Actor, command: CreateTable) -> TableView:
        with command_step(CREATE_TABLE_COMMAND) as step:
            opened = retried_on_duplicate_receipt(lambda: self._create_once(actor, command))
            step.add(table_id=opened.id)
            return opened

    def _create_once(self, actor: Actor, command: CreateTable) -> TableView:
        with self._transactions.begin() as transaction:
            replay = transaction.replay(actor.account_id, command.command_id)
            if replay is not None:
                return view_of(replayed_table(replay, command), actor.account_id, frozenset())
            table = decide_create(
                actor,
                self._new_table_id(),
                command.series_length,
                command.options,
                command.visibility,
                EntryTraces(self.hooks.trace()),
                self._now(),
            )
            transaction.add_table(table, actor.display_name)
            transaction.stamp_empty_since(table.id)
            transaction.add_receipt(create_receipt(actor, command, table))
        self._tell_seats(agents_seated_at(table))
        return view_of(table, actor.account_id, frozenset())

    def sit(self, actor: Actor, command: SitDown, attendance: Attendance) -> CommandResult | None:
        return self._run_command(
            actor,
            attendance,
            command.table_id,
            command.command_id,
            SIT_DOWN_COMMAND,
            sit_payload(command),
            lambda table: self._sit_admitted(table, actor, attendance, command.seat),
        )

    def _sit_admitted(self, table: TableRecord, actor: Actor, attendance: Attendance, seat: int) -> Decision:
        """The sit the table's rules decide, unless it would bring an agent and a person not known yes together."""
        now = self._now()
        sat = auction_plans.sit_with_plans(
            table, actor, seat, drawn_hand(table, self._random_source) if sit_deals(table) else None, now
        )
        if sat.refusal is not None:
            return sat
        refusal = sharing_refusal(join_admission(self.hooks.sharing, table, actor, attendance, now))
        return sat if refusal is None else Decision(table, refusal)

    def run[C: AddressedCommand](
        self, kind: CommandKind[C], actor: Actor, command: C, attendance: Attendance
    ) -> CommandResult | None:
        """Run the command `kind` declares for `command`; the clock is read when the decision is made."""
        return self._run_command(
            actor,
            attendance,
            command.table_id,
            command.command_id,
            kind.name,
            kind.payload(command),
            lambda table: kind.decide(table, actor, command, self._now),
            sent_version=command.version if isinstance(command, VersionedCommand) else None,
        )

    def send_away(
        self, actor: Actor, command: SendAway, attendance: Attendance, sender_groups: frozenset[str]
    ) -> CommandResult | None:
        """Free an agent's chair at once, in every phase of a hand, and take the place from its standing in the same
        transaction: the agent's book row gets a higher epoch and no invitation. The hand waits for a sitter.

        `actor` must be at the table and the agent's owner or a holder of that owner's group among `sender_groups`,
        else `not-allowed`, which writes no receipt. A replay and a refusal write no book row.
        """
        return self._run_command(
            actor,
            attendance,
            command.table_id,
            command.command_id,
            SEND_AWAY_COMMAND,
            send_away_payload(command),
            lambda table: decide_send_away_by(table, command, actor, attendance, sender_groups),
            lambda transaction, table: save_book_after_send_away(transaction, table.id, command.agent_account),
        )

    def replayed_send_away(
        self, actor: Actor, command_id: str, table_id: str, is_agent: Callable[[str], bool]
    ) -> Decision | None:
        """The earlier outcome of this person's send-away under the command id; see `earlier_send_away`."""
        return earlier_send_away(self._transactions, actor, command_id, table_id, is_agent)

    def nudge(self, actor: Actor, table_id: str, request: NudgeRequest, attendance: Attendance) -> NudgeResult | None:
        """Nudge a seat the table waits for from the actor's chair, under the table's row lock, with no new version and
        no receipt; None for a table that is not there. See `nudge_seat`.
        """
        return nudge_seat(self._transactions, actor, table_id, request, attendance, self._now())

    def set_turn_state(self, account_id: str, table_id: str, stopped: str | None, thinking: bool) -> bool:
        return keep_turn_state(self._transactions, account_id, table_id, stopped, thinking, self._now())

    def server_steps(self) -> ServerSteps:
        """The server's own steps, telling what this service tells."""
        return ServerSteps(
            self._transactions,
            self._now,
            self._random_source,
            self._tell_seats,
            self._tell_view,
            self.hooks.trace,
        )

    def unplayed_tables(self, days: int) -> tuple[TableId, ...]:
        return unplayed_tables(self._transactions, days, self._now())

    def end_unplayed_table(
        self, table_id: TableId, days: int, writing: AbstractContextManager[Attendance | None]
    ) -> bool:
        """End a dealt table `days` days past its last deal or step of play, on the server's own account."""
        members = end_unplayed_table(self._transactions, table_id, days, writing, self._now)
        if members is None:
            return False
        self._tell_seats(members)
        return True

    def forget_ended_tables(self, days: int) -> int:
        return forget_ended_tables(self._transactions, days, self._now())

    def stop_playing(self, actor: Actor, command: StopPlaying) -> CommandResult | None:
        """End the table for everyone from a seated person's chair once its series is over, the ended table as the
        answer, else the refusal; None when no live table has the id.
        """
        stopped = stop_playing(self._transactions, actor, command, self._now)
        if stopped is None:
            return None
        self._tell_seats(stopped.members)
        return stopped.result

    def invite_agent(
        self, table_id: TableId, facts: CallFacts, attendance: Attendance
    ) -> Invitation | core.InviteRefusal | None:
        """Write the call as an invitation standing as long as core says from now, if the decision under the locks
        offers it, which it does not where a person not known yes to agents is present; None when no live table has
        the id.
        """
        with self._transactions.begin() as transaction:
            table = transaction.locked_table(table_id)
            entry = transaction.locked_book_entry(table_id, facts.agent_account)
            now = self._now()
            if table is not None:
                facts = replace(facts, present_admission=agent_admission(self.hooks.sharing, table, attendance, now))
            written = decide_invite(table, entry, facts, InvitationId.random(), now)
            if written is None or isinstance(written, core.InviteRefusal):
                return written
            book_row, offer = written
            if is_new := book_row != entry:
                transaction.save_book_entry(book_row)
        if is_new:
            self._tell(frozenset({facts.agent_account}))
        return offer

    def offers_at(
        self,
        table_id: TableId,
        calls: Sequence[CallFacts],
        attendance: Attendance,
        *,
        viewer_account: str,
        viewer_present: bool,
        viewer_groups: frozenset[str],
    ) -> TableOffers | EndedTable | None:
        """Each call's offer, each seated agent's and what the control shows; see `offers_at`."""
        return offers_at(
            self._transactions,
            table_id,
            calls,
            self._now(),
            viewer_account=viewer_account,
            viewer_present=viewer_present,
            viewer_groups=viewer_groups,
            admission_at=lambda table: agent_admission(self.hooks.sharing, table, attendance, self._now()),
        )

    def accept_invitation(
        self, agent: Actor, owner_account: str | None, acceptance: Acceptance, attendance: Attendance
    ) -> AcceptResult:
        """Seat the agent for the invitation it names at the chair it held in the running hand, else at the table's
        lowest free chair, in one transaction under the table's row lock, dealing as a sit does; or refuse and say why.

        `owner_account` is the owner its token names, None for a token that names none, and `attendance` who is
        at the table. The command carries no command id and writes no receipt: a retry finds no
        open invitation and is stale.
        """
        table_id = TableId.parse(acceptance.table_id)
        if table_id is None:
            return AcceptResult(self.accept_at_no_table(acceptance.arguments))
        with self._transactions.begin() as transaction:
            table = transaction.locked_table(table_id)
            entry = transaction.locked_book_entry(table_id, agent.account_id)
            if table is None or entry is None:
                return AcceptResult(self.accept_at_no_table(acceptance.arguments))
            now = self._now()
            decision = decide_accept(
                table,
                entry,
                agent,
                owner_account,
                acceptance,
                owner_present=owner_account in attendance.streams,
                present_admission=join_admission(self.hooks.sharing, table, agent, attendance, now),
                now=now,
                new_hand=drawn_hand(table, self._random_source) if sit_deals(table) else None,
            )
            if decision.entry != entry:
                transaction.save_book_entry(decision.entry)
            if decision.table is not table:
                self._save_decided(transaction, SIT_DOWN_COMMAND, table, decision.table)
        self._tell_tools(agents_seated_at(decision.table) - agents_seated_at(table))
        standing_changed = agents_told_of_new_seating(table, decision.table)
        self._tell(standing_changed | {agent.account_id} if decision.entry != entry else standing_changed)
        self._tell_view(table_id, view_recipients(table, decision.table))
        return AcceptResult(decision.refusal, result_pending(decision.table))

    def accept_at_no_table(self, accepted: AcceptInvitationArguments) -> AcceptInvitationRefusal:
        """The refusal core gives an accept that names no table with a book row of the agent's."""
        return accept_without_row(accepted, self._now())

    def decline_invitation(
        self, agent_account: str, decline: DeclineInvitationArguments
    ) -> DeclineInvitationRefusal | None:
        """End the invitation the agent names as declined, or say why not; see `decline_invitation`."""
        refusal = decline_invitation(self._transactions, agent_account, decline, self._now())
        if refusal is None:
            self._tell(frozenset({agent_account}))
        return refusal

    def standings_of(
        self, agent_account: str, *, serves_view: bool, streaming: Mapping[str, frozenset[str]] | None
    ) -> tuple[Standing, ...]:
        """The agent's standing at each table; `serves_view` is whether its lease runs and `streaming` who streams at
        each table on any pod, None when that is unknown.
        """
        return standings_of(
            self._transactions, agent_account, serves_view=serves_view, streaming=streaming, now=self._now()
        )

    def tell_standing_after_stream(self, table_id: TableId, account_id: str) -> None:
        """Tell the agents seated at the dealt table that their standing may have changed, after a stream of the account
        arrived or ended, whether or not it did; a read that fails raises.
        """
        with self._transactions.begin() as transaction:
            table = transaction.table(table_id)
        if isinstance(table, TableRecord):
            self._tell(agents_told_of_stream(table, account_id))

    def _tell(self, accounts: frozenset[str]) -> None:
        if accounts:
            self.hooks.standings_changed(accounts)

    def _tell_seats(self, accounts: frozenset[str]) -> None:
        """Tell agents that sat down or left: the tools they are offered changed and, with them, their standing; the
        tools notice goes first, so a stream writes it before the `changed` of the same change.
        """
        self._tell_tools(accounts)
        self._tell(accounts)

    def _tell_view(self, table_id: TableId, accounts: frozenset[str]) -> None:
        if accounts:
            self.hooks.view_changed(table_id, accounts)

    def _tell_tools(self, accounts: frozenset[str]) -> None:
        if accounts:
            self.hooks.tools_changed(accounts)

    def _run_command(
        self,
        actor: Actor,
        attendance: Attendance,
        table_id: str,
        command_id: str,
        command: str,
        payload: str,
        decide: Callable[[TableRecord], Decision],
        after_accepted: Callable[[TableTransaction, TableRecord], None] | None = None,
        sent_version: int | None = None,
    ) -> CommandResult | None:
        """Run the command once; `after_accepted` writes more inside the transaction, after an accepted first run. A
        refusal's line carries the seat, `sent_version` and the table's version.
        """
        with command_step(command, table_id) as timed:
            return noted(
                timed,
                retried_on_duplicate_receipt(
                    lambda: self._run_command_once(
                        timed,
                        sent_version,
                        actor,
                        attendance,
                        table_id,
                        command_id,
                        command,
                        payload,
                        decide,
                        after_accepted,
                    )
                ),
            )

    def _run_command_once(
        self,
        timed: StepTimer,
        sent_version: int | None,
        actor: Actor,
        attendance: Attendance,
        table_id: str,
        command_id: str,
        command: str,
        payload: str,
        decide: Callable[[TableRecord], Decision],
        after_accepted: Callable[[TableTransaction, TableRecord], None] | None,
    ) -> CommandResult | None:
        """Lock the table row, replay by actor and command id, decide, write, store the receipt; None for no table."""
        identifier = TableId.parse(table_id)
        if identifier is None:
            return None
        with self._transactions.begin() as transaction:
            table = transaction.locked_table(identifier)
            if table is None:
                return None
            replay = transaction.replay(actor.account_id, command_id)
            changed = table
            if replay is None:
                decision = decide(table)
                if decision.refusal is None:
                    decision = replace(decision, table=self._save_decided(transaction, command, table, decision.table))
                    if after_accepted is not None:
                        after_accepted(transaction, decision.table)
                    changed = decision.table
                if decision.refusal not in _NO_OUTCOME_REFUSALS:
                    # A refused authority or admission is no outcome: the id stays free once the person has the right
                    # or the list admits her.
                    transaction.add_receipt(command_receipt(actor, command_id, command, payload, decision))
            else:
                decision = replayed_decision(replay, command, payload)
            present = present_at(decision.table, attendance)
            result = CommandResult(
                view_of(decision.table, actor.account_id, present, self._now()), decision.refusal, decision.holder
            )
            if decision.refusal is not None:
                refusal_facts(timed, table, actor, sent_version, result.view.hand)
        self._tell_change(table, changed)
        return result

    def _tell_change(self, before: TableRecord, after: TableRecord) -> None:
        """Tell the agents a committed change of a table concerns."""
        told = agents_seated_at(before) ^ agents_seated_at(after)
        self._tell_seats(told)
        self._tell(agents_told_of_new_seating(before, after) - told)
        self._tell_view(after.id, view_recipients(before, after))

    def tell_left(self, saved: Iterable[tuple[TableRecord, TableRecord]], called_off: frozenset[str]) -> None:
        """Tell the agents what an erasure changed once it has committed: each table it saved, before and after, and
        the standing of each agent whose open call it cleared.
        """
        for before, after in saved:
            self._tell_change(before, after)
        self._tell(called_off)

    def _save_decided(
        self, transaction: TableTransaction, command: str, before: TableRecord, after: TableRecord
    ) -> TableRecord:
        """Save the decided table and answer the record saved, which holds the time its version began to wait."""
        now = self._now()
        played = is_deal_or_step_of_play(command, before, after)
        saved = save_traced(transaction, before, after, self.hooks.trace(), played_at=now if played else None, now=now)
        if hand_was_dealt(after) and not hand_was_dealt(before):
            transaction.clear_empty_since(after.id)
        if hand_ended(before, after):
            transaction.store_next_deal(after.id, NEXT_DEAL_PAUSE_SECONDS, replace=True)
        return saved
